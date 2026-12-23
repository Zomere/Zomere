# 数据库迁移

## 为什么需要这个目录

后端的建表用的是 SQLAlchemy `Base.metadata.create_all()`，它**只会创建不存在的表，不会给已有表添加字段**。

所以每次给老表加列，都必须单独执行 SQL 文件，否则：

- 本地开发库（已存在旧表）→ 代码引用的新字段不存在，接口直接报错；
- 服务器上的库（已存在旧表）→ 同理，且更隐蔽（因为本地可能已经手动加过列了）。

## 使用方法

**按编号顺序执行**，每次部署前检查是否有新增文件：

```bash
mysql --default-character-set=utf8mb4 -u root -p qiguangzhen < apps/server/migrations/001_v2_teacher_review.sql
```

`--default-character-set=utf8mb4` **不能省略**——脚本里有中文注释，用默认字符集会报
`ERROR 1366 Incorrect string value`。

## 脚本特性

- **幂等**：可以重复执行，不会因为字段已存在而报错。实现方式是先用
  `information_schema.columns` 判断，不存在才 `ALTER`。
- **自带校验**：执行结束会输出一张核对表，预期最后一列数字与注释一致。
  数字不对说明有字段没加上，需人工排查。

## 迁移清单

| 文件 | 内容 | 对应需求 |
|---|---|---|
| `001_v2_teacher_review.sql` | users 加 5 列（工号/电话/邮箱/密码/最近登录）<br>submissions 加 4 列（分数/等级/退回次数/批改留痕）<br>echo_posts 加 1 列（展示范围） | N2/N5/N10、M14/M16/M19、G9 |

## 提示：正式环境建议换专业迁移工具

当前这套手写 SQL + 幂等存储过程的方式，适合本项目当前的规模（3 张表、10 个字段）。
若后续表结构变更频繁，建议迁移到 Alembic，可以实现版本回溯与自动生成。

在此之前，请务必：**每次改 `app/models/__init__.py` 的字段，就在本目录新增一个编号 SQL 文件**，
不要只把 ALTER 语句写在提交说明里——提交说明会被遗忘，脚本不会。