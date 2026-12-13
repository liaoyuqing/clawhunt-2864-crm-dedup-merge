# 会员空间平台 · 联系人查重与合并（S2-CRM-034）

Backend delivery for contact duplicate detection and merge: five weighted rules,
duplicate-check / merge endpoints, transactional merge with unique-index safety,
and primary-identity preservation.

## 1. 运行环境

- Python 3.11+（开发与验证使用 3.11）
- FastAPI + Uvicorn，SQLAlchemy 2，Alembic，Pydantic v2
- PostgreSQL 16 + pgvector + pg_trgm（规则 5 依赖 pg_trgm 相似度）
- Redis 未在本单强制使用；若接入可作为会话/限流组件，不影响本单逻辑
- 依赖安装：`pip install -r requirements.txt`（或使用项目内 `pyproject.toml` 的 `uv sync`）
- 验证时实测版本：Python 3.11、FastAPI 0.168、SQLAlchemy 2.1、Alembic 1.20、psycopg 3.3、PostgreSQL 16.16 + pgvector 0.8.7 + pg_trgm 1.6

## 2. 配置（全部来自环境变量）

| 变量 | 说明 |
| --- | --- |
| `CRM_DATABASE_URL` | SQLAlchemy 连接串，例：`postgresql+psycopg://<user>:<password>@<host>:<port>/<db>`；缺失时启动即报错，不内置任何默认值 |
| `CRM_TEST_DATABASE_URL` | 仅测试使用，pytest 会据此重置 schema 并执行 `alembic upgrade head` |

本单不引入任何向境外发送数据的第三方 SDK；仓库内不含任何凭据、内网地址或真实数据。

## 3. 启动与测试

```bash
# 迁移
alembic upgrade head

# 启动服务
uvicorn crm.main:app --host <host> --port <port>

# 健康检查
curl http://<host>:<port>/healthz

# 运行全部测试（需 PostgreSQL 16）
CRM_TEST_DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:<port>/<db> python -m pytest -q
```

## 4. 查重规则（`crm/dedup/contact.py`）

所有比较在规范化函数之后进行（`crm/dedup/normalize.py`）：姓名折叠空白并转小写；手机号去非数字并去除 `0086`/`86` 前缀；邮箱去空格转小写；unionid 去首尾空格。

| 规则 code | 分值 | 命中条件 |
| --- | --- | --- |
| `mobile` | 100 | 规范化手机号相同 |
| `wechat_unionid` | 100 | 规范化 unionid 相同 |
| `email` | 90 | 规范化邮箱相同 |
| `same_company_same_name` | 80 | 同一 `company_id` 且规范化姓名相同 |
| `similar_company_name` | 60 | 规范化姓名相同且企业名称相似度 >= 0.6 |

单条命中取该规则分值，多条命中取最高分；返回按分数降序、姓名、id 排序，默认最多 20 条。

### 关于 pg_trgm 与中文企业名

pg_trgm 仅保留字母数字类“词字符”，在 PostgreSQL 16 的 pg_trgm 1.6 中，纯中文字符串不产生任何 trigram，`similarity()` 恒为 0。因此规则 5 将企业名称先渲染为 UTF-8 十六进制字节串再交给 `similarity()`：相同名称得 1.0，高度相似名称仍显著高于 0.6，互不相同名称低于 0.6。这样既保留 pg_trgm 的相似度语义，又让中文企业名可用；阈值保持 0.6。

## 5. 接口

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/crm/contacts/duplicate-check` | `crm.contact.read` | 入参 `{name, mobile, email, company_id}`，返回 `{count, matches[]}` |
| GET | `/api/crm/contacts/{contact_id}/duplicates` | `crm.contact.read` | 对已存联系人做查重，自动排除自身 |
| POST | `/api/crm/contacts/merge/preview` | `crm.contact.merge` | 只读预览：字段冲突、将迁移的互动/线索行数、阻塞项，不写库 |
| POST | `/api/crm/contacts/merge` | `crm.contact.merge` | 事务合并：`{master_id, duplicate_ids(1-5), field_choices, confirm:true}` |
| GET | `/api/crm/contacts/{contact_id}` | `crm.contact.read` | 取证用：读取单条联系人 |
| GET | `/api/crm/contacts/{contact_id}/interactions` | `crm.contact.read` | 取证用：读取联系人名下互动 |
| GET | `/healthz` | 公开 | 健康检查 |

### 合并事务顺序（`crm/services/merge.py`）

1. 校验 `confirm=true`、目标存在、主记录未被合并；按 id 升序 `SELECT ... FOR UPDATE` 行锁，避免死锁。
2. 双方已绑定且 unionid 不同 → `409 CRM_MERGE_WECHAT_CONFLICT`；单方绑定时主记录继承绑定与 `wechat_bound_at`。
3. 被合并记录是另一企业的 primary、且合并后主记录不属于该企业 → `409 CRM_MERGE_PRIMARY_CONFLICT`。
4. 字段取值：`auto` 时主记录非空优先，否则取被合并记录；`field_choices` 可强制 `master`/`duplicate`。会员身份取 `primary > staff > none` 最高者。
5. **先清空**被合并记录的 mobile/email/wechat_unionid/wechat_openid 并 flush，**再写**主记录选定值并 flush——PostgreSQL 逐语句校验部分唯一索引，两步分开可避免瞬时重复键。
6. 互动表与线索表 `contact_id` 改指主记录；被合并记录写 `merged_into_id` 并置 `deleted_at` 软删。
7. 调用 `record_change(action="merge")` 后提交。

错误响应统一为 `{"detail":{"code","message","conflicts"}}`。业务码：`CRM_MERGE_INVALID`(400)、`CRM_CONTACT_NOT_FOUND`(404)、`CRM_MERGE_WECHAT_CONFLICT`(409)、`CRM_MERGE_PRIMARY_CONFLICT`(409)。

## 6. 数据模型（`crm/models.py`，迁移 `alembic/versions/0001_initial.py`）

- 业务表统一含 `id`(UUID)、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`（软删除）。
- `crm_companies`、`crm_contacts`、`crm_interactions`、`crm_leads`。
- 部分唯一索引（`WHERE <列> IS NOT NULL AND deleted_at IS NULL`）：`(org_id, mobile)`、`(org_id, email)`、`(org_id, wechat_unionid)`。
- `member_level` 取值受 CHECK 约束：`primary` / `staff` / `none`。金额字段在本单不涉及。

## 7. 依赖工单的桩与对接点

本单依赖 S2-IAM（身份、角色与数据范围）。当前实现使用请求头桩，未接入真实 IAM：

| 桩 | 位置 | 对接点 |
| --- | --- | --- |
| IAM 身份 | `crm/deps.py` 的 `request_context` | 读取 `X-Org-Id`（必填，缺失返回 401）、`X-User-Id`、`X-Permissions`（逗号分隔）。上线时替换为 S2-IAM 的鉴权中间件/依赖，保持 `RequestContext` 不变即可 |
| 权限码 | `crm/deps.py` 常量 | `crm.contact.read`、`crm.contact.merge`，需与 IAM 角色策略映射 |
| 变更留痕 | `crm/services/change_log.py` 的 `record_change` | 合并成功后以 `action="merge"` 调用；默认使用 `NullChangeRecorder` 空桩，通过 `set_change_recorder` 注入真实实现 |

## 8. 测试与证据

```bash
CRM_TEST_DATABASE_URL=<url> python -m pytest -q
```

- `tests/test_dedup_rules.py`：5 条规则的命中与不命中用例、规范化函数、两个查重端点。
- `tests/test_merge_mobile.py`：主记录补手机号、唯一索引仍生效（AC2）。
- `tests/test_merge_wechat_conflict.py`：unionid 冲突 409 且两记录未改动、单方绑定继承（AC3）。
- `tests/test_merge_interactions.py`：互动与线索全部迁到主记录名下（AC4）。
- `tests/test_merge_primary.py`、`tests/test_merge_validation.py`、`tests/test_permissions.py`：主身份保留、参数校验、预览不写库、权限门禁。

测试数据库由 `tests/conftest.py` 在每个 session 重置 schema 后执行 Alembic 迁移，测试数据全部为虚构数据。

## 9. 目录结构

```
crm/                应用代码（config/db/models/schemas/deps/main/api）
crm/dedup/         规范化函数与五条查重规则
crm/services/      合并服务与变更留痕桩
alembic/           迁移脚本与版本 0001
tests/             pytest 用例、工厂与鉴权辅助
evidence/          真实运行日志（UTF-8）
docs/checks/       逐条 AC 取证日志
```
