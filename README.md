# 考研资料库

面向考研 11408 及相近组合的本地备考应用，默认方案为数学一 / 英语一 / 政治 / 408，可在「考试方案」里切换为数学二 + 英语二 + 408、自命题或其他自定义组合。单用户、离线优先，资料与学习记录全部保存在本机。

## 下载

只想直接用的话，去 [Releases](https://github.com/dawn95276/kaoyan-library/releases/latest) 下载最新发布包 `kaoyan-library-v1.0.2.zip`，解压后双击里面的 `首次安装.bat`，脚本会检查 Python、装依赖并启动应用。

- **发布包（Releases 里的 zip）**：对应打好的版本 tag，内容只有项目源码 + `首次安装.bat`，不含 `data/`、`logs/`、`config.local.json`、`__pycache__` 与 `.git`，可以直接当成品用。
- **Code → Download ZIP（源码 ZIP）**：只是当前分支的源码快照，没有版本号与发布说明，可能包含尚未发布的改动；需要自己按下面的「启动」手动装依赖。

## 启动

```powershell
# 首次运行安装依赖
python -m pip install -r requirements.txt

# 日常使用：双击 启动考研资料库.bat（或在终端执行同名脚本）
# 调试：带控制台输出的启动方式
python app.py --console
```

- `启动考研资料库.bat` 用 `pythonw` 在后台拉起服务，脚本本身立即退出，不会留下黑窗口；日志写在 `logs/server.log`（超过 2MB 自动滚动为 `server.log.1`）。
- 浏览器会自动打开 <http://127.0.0.1:5000>；端口已被占用时不会重复启动，只把浏览器指向正在运行的实例。
- 可选参数与环境变量：`--port 5000` / `--no-browser`、`KAOYAN_PORT`、`KAOYAN_NO_BROWSER=1`。

### 关闭网页后自动退出

为了不在后台常驻，服务会盯着浏览器页签：

- 每个页签每 10 秒发一次心跳，关闭页签时再用 `sendBeacon` 通知一次；
- 所有页签都关闭、并且超过「超时秒数」（默认 60 秒）没有心跳，服务自行退出并释放端口；
- 多个页签同时打开时以仍在心跳的页签为准，任一存活都不会退出；页签被强制结束（没发关闭通知）时，20 秒无心跳即视为已关闭；
- 在「设置 → 运行与退出」里可以关掉这个行为或调整秒数；关掉后与旧版本一致，需要手动结束进程；
- 退出前会正常关闭 SQLite 连接；进行中的学习计时会话保存在数据库里，下次启动仍会显示待结算提示。

## 目录结构

```
app.py                     # 启动入口：无窗口启动、--console 调试、自动退出
启动考研资料库.bat           # 双击启动（pythonw 后台运行，不留黑窗口）
kaoyan/
  __init__.py              # 应用工厂：蓝图注册、过滤器、全局上下文、错误页
  config.py                # 路径、科目与章节种子、分类常量
  db.py                    # SQLite 连接、建表、首次初始化
  migrations.py            # 启动时自动补齐字段，改动前备份数据库
  runtime.py               # 进程级运行环境：日志、唤起浏览器、页面关闭后自动退出
  utils.py                 # 文件识别、格式化、轻量 Markdown 渲染
  local_config.py          # 本地密钥配置（config.local.json）读写
  blueprints/              # 按功能拆分的路由
    dashboard.py           # 总览
    subjects.py            # 科目板块（含 408 四个子板块）
    materials.py           # 资料上传 / 筛选 / 预览 / 下载 / 删除
    knowledge.py           # 知识点：图片 / PDF 导入、确认、检索
    chapters.py            # 章节体系：科目 → 章节 → 小节维护
    schemes.py             # 考试方案：预设切换、科目与子板块自定义
    notes.py               # Markdown 笔记
    tasks.py               # 待办任务
    study.py               # 手动记录时长 + 学习计时器
    stats.py               # 统计与热力图
    settings.py            # 设置、备份导出、运行与退出开关
    api.py                 # 标签联想、快捷统计、页面心跳
  services/                # 业务服务层（可被多个蓝图复用）
    subjects.py            # 科目树、设置、按科目聚合
    presence.py            # 标签页在线状态（关闭网页后自动退出用）
    materials.py           # 资料查询、标签、文件落盘
    study.py               # 时长、连续打卡、倒计时、热力图
    study_timer.py         # 服务端学习计时器与会话查询
    knowledge.py           # 抽取、归类建议、草稿与入库
    chapters.py            # 章节增删改、排序与使用量
    schemes.py             # 方案切换、科目与子板块维护
    pdf_import.py          # PDF 页数解析与逐页渲染
    ocr/                   # 可插拔识别后端
      __init__.py          # provider 工厂与状态
      local_rapid.py       # 本地离线 OCR（RapidOCR）
      vision_llm.py        # 视觉大模型（OpenAI 兼容接口）
templates/                 # Jinja 页面模板
static/css/style.css       # 全部视觉样式（明暗主题）
static/js/                 # 上传抽屉、主题、知识点联动
data/                      # 运行后生成：kaoyan.db + uploads/ + backups/
logs/                      # 运行后生成：server.log（不纳入版本管理）
```

## 功能

- **资料库**：多文件批量上传、拖拽上传、按科目 / 408 子板块 / 类型 / 状态 / 标签筛选，标题与正文搜索，PDF / 图片 / 音视频 / 文本在线预览，Word / PPT / Excel 支持“本机打开”，收藏、学习进度、下载与删除。
- **学习笔记**：Markdown 编辑与渲染，可关联板块与资料，支持置顶。
- **知识点**：图片导入或 PDF 拆页导入 → 识别 → 抽取 → 自动归类建议（科目 → 章节 → 小节）→ 人工确认后入库，支持按板块与关键词检索。
- **章节体系**：按科目维护章节与小节，可增删改、上下排序、维护关键词；删除章节时知识点保留并变为未归类。
- **考试方案**：预置 11408、数二英二 + 408、数学一 / 英语一 / 政治 / 自命题三套方案，也可完全自定义科目与专业课子板块；切换只隐藏空科目，已有资料、笔记、任务、知识点始终保留在原科目下。
- **双向关联**：资料详情页展示由它导入的知识点，知识点卡片可跳回来源资料。
- **任务与统计**：待办任务、每日学习时长、连续打卡、14 天趋势、13 周热力图、板块投入与资料分布。
- **学习计时器**：右下角一键「开始学习」，界面不跳转不遮挡；顶部状态条实时显示「学习中 00:00:00 · 结束」。学习期间自动记录看了哪些资料、知识点、写了哪些笔记、完成了哪些任务，结束时生成可编辑的学习记录并进入统计。
- **设置**：目标院校、考试日期与倒计时、每日目标、主题、识别后端、数据目录与 JSON 备份。

## 知识点导入流程

1. 进入「知识点 → 图片导入」，选择一张讲义 / 笔记图片。
2. 系统调用识别后端得到文字，按标题和编号切分成知识点候选。
3. 根据章节关键词库（数学 / 英语 / 政治 / 408 四门）给出「科目 → 章节 → 小节」建议。
4. 在确认页逐条修改标题、内容与归类，可增删条目、补充原文后重新抽取。
5. 点击「确认入库」后才写入 `knowledge_points` 表，草稿保存在 `import_drafts`。

识别失败不会阻塞流程：确认页可以手动粘贴文字后重新抽取。

## PDF 拆页导入

1. 进入「知识点 → PDF 拆页导入」，上传 PDF 或直接选择资料库里已有的 PDF。
2. 选择页码范围：支持 `3`、`2-5`、`1,4,7-9`，留空表示从第 1 页开始；一次最多处理 20 页。
3. 系统用 pypdfium2 逐页渲染成 PNG，再逐页识别、抽取知识点，生成一个批次。
4. 批次页可按页码逐页确认，确认完一页自动跳到下一页，全部完成后回到批次总览。

来源 PDF 与拆出的页面图片保存在 `data/uploads/knowledge/`，知识点入库后会在资料详情页反向显示。

## 学习计时器

1. 点右下角「开始学习」即开始，不弹表单、不跳转、不遮挡；顶部出现状态条「学习中 00:00:00 · 结束」。
2. 学习期间照常浏览资料、知识点、写笔记、做任务；系统自动记录这些行为，用于生成「这次学习中我干了什么」。
3. 点状态条上的「结束」进入结算页：自动汇总行为（如「看了 3 份资料、2 条知识点，写了 1 篇笔记」），可补充或删改内容，可改科目，也可跳过（记未分类）。
4. 科目默认沿用上次结算时选择的科目，首次为未分类；结算后记住为下次默认。
5. 计时状态保存在服务端：刷新、误关浏览器后重新打开，顶部会继续显示本次学习；结束未结算时会提示「待结算」。
6. 同一时间只允许一个进行中的会话，重复开始会被拦截；结算只写一次学习记录，不会重复累计。
7. 超过 4 小时的会话在结束前会二次确认，超过 90 分钟会温和提醒一次，不会强制中断。
8. 完整明细在「学习统计 → 计时会话 → 查看全部」，可按科目与日期筛选，并可事后补录科目或修改记录内容。

## 考试方案与科目自定义

- 预置方案：11408、数二英二 + 408、数学一 / 英语一 / 政治 / 自命题，另有「完全自定义」。
- 切换规则：缺失的预设科目会自动创建；数学二、英语二首次创建时会复制对应章节（数学二不含概率论）。
- 空科目会被隐藏，已有资料 / 笔记 / 任务 / 知识点的科目会保留并在提示中列出，避免误伤。
- 自定义：可新增、改名、删除科目与专业课子板块；删除只允许空科目，有内容会被拦截。
- 所有内容通过 `subject_id` 关联，切换方案只改变科目的显示状态，不迁移、不删除任何数据。

## 识别后端配置

密钥与模型配置在项目根目录的 `config.local.json`（已被 `.gitignore` 忽略，不会进入版本库），也可用环境变量 `KAOYAN_VISION_API_KEY` 覆盖密钥。三项均可替换：`base_url`、`model`、`api_key`。

```json
{
  "ocr": { "provider": "vision" },
  "vision": {
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-flash",
    "api_key": "sk-..."
  }
}
```

- `provider = "vision"`：走视觉大模型；失败时若本机装有 RapidOCR，会自动兜底。
- `provider = "local"`：完全离线，使用 RapidOCR（`pip install rapidocr_onnxruntime`）。

### 端点实测结论（2026-12-19）

用提供的 key 做了最小可用性验证：

| 端点 | 结果 | 说明 |
| --- | --- | --- |
| `https://api.deepseek.com/models` | 200 | 返回 `deepseek-flash`（DeepSeek-V4.1-Flash，输入模态含 text + image）与 `deepseek-v4-pro` |
| `https://api.deepseek.com/chat/completions` | 200 | 文本对话正常；传入中文讲义截图后，`deepseek-flash` 能完整识别文字、公式与编号 |
| `https://ark.cn-beijing.volces.com/api/v3/models` | 401 | `AuthenticationError: The API key format is incorrect`，说明该 key 不属于火山方舟 |
| 方舟视觉调用（`deepseek-v4.1-flash` / `doubao-seed-2.1-lite`） | 401 | 同一原因，key 不匹配 |

结论：该 key 属于 **DeepSeek 官方平台**，并且 `deepseek-flash` 支持读图，因此图片识别已切换为 DeepSeek 视觉模型，无需本地 OCR 也能工作。

若以后要改用火山方舟托管的视觉模型，需要在方舟控制台完成：

1. 开通「DeepSeek-V4.1-Flash」或「Doubao-Seed-2.1-lite」等视觉模型；
2. 在「API Key 管理」创建方舟专属 Key（方舟 key 与 DeepSeek 官方 key 不通用）；
3. 在应用「设置 → 知识点图片识别」中把 Base URL 改为 `https://ark.cn-beijing.volces.com/api/v3`，模型 ID 填控制台里的推理接入点 ID，并保存新的 Key。

## 数据与备份

- 数据库：`data/kaoyan.db`（`study_sessions` 计时会话、`study_events` 学习行为、结算后的 `study_logs`）
- 资料文件：`data/uploads/<科目>/`
- 知识点图片与 PDF 拆页：`data/uploads/knowledge/`
- 自动备份：`data/backups/kaoyan_<时间>_migration.db`，最多保留 8 份
- 设置页可一键打开数据目录、导出 JSON 备份；换电脑时复制整个项目目录即可。

### JSON 备份格式

「设置 → 导出 JSON 备份」导出的是单文件 JSON，顶层为 `exported_at`（导出时间）加 15 张业务表，每张表对应一个数组：

| 表 | 内容 |
| --- | --- |
| `subjects` | 科目与子板块 |
| `chapters` | 章节 / 小节 |
| `materials` | 资料记录（文件本身在 `data/uploads/`，不在 JSON 里） |
| `tags` / `material_tags` | 标签与资料标签关联 |
| `knowledge_points` | 知识点 |
| `import_drafts` | 知识点导入草稿（含已确认批次） |
| `notes` | 笔记 |
| `tasks` | 待办任务 |
| `study_logs` | 学习时长记录（统计口径来源） |
| `study_sessions` / `study_events` | 计时会话与学习行为 |
| `review_cards` / `review_logs` | 错题与复习记录 |
| `settings` | 全部设置项（含 `schema_version`） |

`search_index` 是 FTS5 派生索引，不写进备份：索引为空时启动会自动按现有内容重建，也可以在「全文检索」页手动点「重建索引」。

当前版本只提供导出，**没有内置的 JSON 导入 / 恢复功能**；恢复时优先用整库回滚（停止服务，把 `data/backups/` 里对应时间的 `.db` 复制回 `data/kaoyan.db`）。确实需要从 JSON 重建时，按上表顺序（先 `subjects` / `chapters`，最后 `settings`）写回即可，`search_index` 无需迁移。

启动时会自动执行轻量迁移：先备份数据库，再补齐新增字段，并把默认考试日期统一为 `2027-12-19`、默认称呼与院校改为中性占位（「同学」「目标院校」）。迁移是幂等的，无变化时不备份。需要回滚时：停止服务，把 `data/backups/` 里对应时间的备份文件复制回 `data/kaoyan.db` 即可。

## 许可证

本项目以 [MIT License](LICENSE) 开源发布，可自由使用、修改与分发，请保留版权与许可声明。

