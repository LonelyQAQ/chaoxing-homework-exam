# 超星作业/试卷页面操作配方

本文件提供可复制的 DOM 选择器、浏览器执行片段与坑点清单，配合 `SKILL.md` 的工作流使用。

## 1. 页面识别与标签页激活

- 作业作答页 URL 含 `/mooc-ans/mooc2/work/dowork`，参数 `workId=<id>` 标识作业；新作业是新 workId 的新标签页，旧作业可能仍开着。
- 考试页 URL 含 `/exam-ans/exam/test/reVersionTestStartNew`，参数含 `id=`、`tId=`。
- 认领标签页：从 `browser.user.openTabs()` 里按 title（「作业作答」/「考试」）精确匹配后 `claimTab`。
- 激活步骤：
  1. `computer.activate_window({ window: edgeWindow })`
  2. `computer.get_window_state({ window: edgeWindow, include_text: true })`
  3. 从可访问性树找 `选项卡项目 ... 作业作答` 或 `... 考试`，`computer.click({ window: edgeWindow, element_index })`。
- 目标标签页在后台或 Edge 最小化时，Playwright 的点击、聚焦、刷新会长时间挂起；cancel 后动作已部分执行，需重新观察页面再继续。

## 2. 作业作答页（dowork）

- 题目容器：`[id^="question"]`（排除 `#questionIds`）；每题一个 UEditor：`iframe#ueditor_0..N-1`。
- 图片按钮：`[id^="question"] [id$="_body"]` 中 `title="图片"` 的元素，点击前记录其 id。
- 「暂时保存」是 `getByRole('link', { name: '暂时保存', exact: true })`；「提交」是 button，禁止点击。

### 2.1 文字答案（execCommand）

```js
await hw.playwright.locator('#ueditor_0').evaluate((el, text) => {
  const doc = el.contentDocument;
  const body = doc.body;
  body.focus();
  const range = doc.createRange();
  range.selectNodeContents(body);
  const sel = doc.getSelection();
  sel.removeAllRanges();
  sel.addRange(range);
  doc.execCommand('insertText', false, text);
  return body.innerText.trim();
}, answerText);
```

- 不要用 `frameLocator('#ueditor_N')`：多个同 URL 的 javascript iframe 会报 `FRAME_AMBIGUOUS`，改用 iframe 元素 `locator('#ueditor_N').evaluate`。
- 换行会生成 `<p>`，缩进生成 `&nbsp;`；保存刷新后文本长度略减属正常。
- 读取页面状态时避免 `locator('body').evaluate(() => document...)` 或对题干元素做 evaluate：会触发 `BROWSER_AUTH_REQUIRED`；改用 `locator('body').innerText()` 和逐元素 `locator('#id').evaluate(el => el.value)`。

### 2.2 填空题

- 每个空都是独立的 UEditor iframe`#ueditor_N`；旁边 `#answerEditor<qid><k>` textarea 只是隐藏同步源。
- 直接 `fill` textarea 会在保存时被 UEditor sync 覆盖为空；必须按 2.1 向对应 iframe 填答案。
- 映射方法：`locator('iframe[id^="ueditor_"]').evaluateAll(els => ...)` 取 `closest('.Answer')` 的「第N空」与 `closest('[id^="question"]')` 的 qid。

### 2.3 单选题与多选题

- 选项：题目容器内 `div.answerBg`（`onclick="addChoice(this)"`），内部 `span[data]` 为 A/B/C/D，`.answer_p` 为选项文本。
- 点击：`locator('#question... .answerBg').nth(idx).click()`；选中后 span class 含 `check_answer`，容器 `aria-checked="true"`，隐藏 input`#answer<qid>` 写入字母。
- 题目选项按文本匹配答案再点击；保存刷新后核对 hidden input 与选中 span。

### 2.4 图片上传

- 先确认作业作答标签页是 Edge 当前激活标签页。
- 点击图片按钮 → `#edui_fixedlayer iframe` 中宽度大于 50 的可见 iframe（src 含 `imageNew.html`）。
- 取上传按钮中心：`el.contentDocument.querySelector('#pickfiles .webuploader-pick').getBoundingClientRect()`，对 iframe 元素执行 `click({ position: { x: centerX, y: centerY }, force: true })`。
- 隐藏 `input[type=file]`（opacity:0）覆盖在按钮上；`waitForEvent('filechooser')` 不触发，CDP `DOM.setFileInputFiles` 被拒；必须触发系统「打开」框。
- 系统「打开」框处理：

```js
const ws = await computer.list_windows();
const od = ws.find(w => w.title === '打开');
const dlg = await computer.get_window({ id: od.id, app: od.app });
await computer.activate_window({ window: dlg });
const st = await computer.get_window_state({ window: dlg, include_screenshot: false, include_text: true });
const m = String(st.accessibility?.tree || '').match(/^\s*(\d+) 编辑.*文件名/m);
await computer.set_value({ window: dlg, element_index: Number(m[1]), value: asciiFilePath });
await computer.press_key({ window: dlg, key: 'Return' });
```

- `type_text` 会因焦点落在文件列表而失败；用 ASCII 临时路径副本（如 `D:\tmp\...\upload\qN.png`）最稳。
- 上传后图片插在光标处；移动到末尾独立 `<p>`：

```js
const img = body.querySelectorAll('img')[body.querySelectorAll('img').length - 1];
const p = doc.createElement('p');
img.parentNode.removeChild(img);
p.appendChild(img);
body.appendChild(p);
```

- 替换旧图：先移除旧 `<img>` 再上传；不要批量删除「空」段落（代码空行是 `<p><br></p>`）。
- 多图题：保留已有图片，追加 `<p>运行结果：</p>` 后再上传第二张。

### 2.5 附件下载

- 附件是 `iframe.attach-iframe`（src 含 `insertCloud.html`，带 `objectid`、`filename` 属性），内部 `.attach` 卡片用 `parent.postMessage` 通知父页。
- JS `el.click()` 不触发下载；curl 附件 URL 返回反爬 HTML。
- 真实点击并捕获下载：

```js
const g = await hw.playwright.locator('iframe.attach-iframe').nth(i).evaluate(el => {
  const r = el.contentDocument.querySelector('.attach').getBoundingClientRect();
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
});
const dlP = hw.playwright.waitForEvent('download');
await hw.playwright.locator('iframe.attach-iframe').nth(i).click({ position: g, force: true });
const dl = await dlP;
const savedPath = await dl.path(); // 通常落在 D:\下载\原文件名
```

### 2.6 保存与刷新验证

- 点「暂时保存」后等待 2.5s；刷新页面等待 3.5s；重新读取每题 `#ueditor_i` 的 `innerText` 长度与 `img` 数量、hidden input / `check_answer` 状态。
- 确认页面文本仍含「未提交」；出现空值说明没有保存成功或填错元素，修正后重新保存。

## 3. 试卷页（exam-ans）

- 当前题容器 `.TiMu`（其 `innerText` 会含整页，不要拿它取题干）；题干 `.TiMu .mark_name`；选项 `.TiMu .answerBg`；右侧题号 `ul.topicNumber_list li`（25 个）。
- 读题循环：

```js
const nav = exam.playwright.locator('ul.topicNumber_list li');
for (let i = 0; i < 25; i++) {
  await nav.nth(i).click();
  let stem = '';
  for (let t = 0; t < 40; t++) {
    await exam.playwright.waitForTimeout(250);
    try { stem = (await exam.playwright.locator('.TiMu .mark_name').innerText()).trim(); } catch (e) { continue; }
    if (stem.replace(/\s+/g, ' ').startsWith((i + 1) + '.')) break;
  }
  await exam.playwright.waitForTimeout(250);
  const optRaw = await exam.playwright.locator('.TiMu .answerBg').allTextContents();
}
```

- 异步加载延迟明显：曾出现第 2 题未加载、被缓存成上一题；必须校验题号，失败重试或单独补读。
- 填选按选项文本匹配，不按字母顺序（防选项乱序）：

```js
const opts = (await exam.playwright.locator('.TiMu .answerBg').allTextContents())
  .map(x => x.split('\n').map(s => s.trim()).filter(Boolean));
const idx = opts.findIndex(parts => parts.slice(1).join(' ').toLowerCase().includes(word.toLowerCase()));
await exam.playwright.locator('.TiMu .answerBg').nth(idx).click();
```

- 复核时切题后先等 500ms 再读 `span.check_answer`：否则会读到上一题选中项；更稳的是读取被选选项文本与答案词比对。
- 对 `.TiMu .mark_name` 的 evaluate 会触发 `BROWSER_AUTH_REQUIRED` 误报，改用 `innerText()`。
- 缓存文件：`D:\作业\<试卷名>\questions.json`（num/stem/options）与 `answers.json`（num/answer/word/note）。只填不交卷。

## 4. VSCode 纯代码截图与结果图

### 4.1 隐藏界面元素的临时设置

在代码目录写 `.vscode/settings.json`：

```json
{
  "editor.lineNumbers": "off",
  "editor.minimap.enabled": false,
  "editor.glyphMargin": false,
  "editor.folding": false,
  "editor.renderLineHighlight": "none",
  "editor.scrollBeyondLastLine": false,
  "editor.scrollbar.vertical": "hidden",
  "editor.scrollbar.horizontal": "hidden",
  "breadcrumbs.enabled": false,
  "editor.fontSize": 16,
  "editor.lineHeight": 24,
  "editor.padding.top": 12,
  "editor.unicodeHighlight.nonBasicASCII": false,
  "editor.unicodeHighlight.ambiguousCharacters": false,
  "editor.unicodeHighlight.invisibleCharacters": false,
  "editor.guides.indentation": false,
  "editor.guides.bracketPairs": false,
  "editor.guides.highlightActiveIndentation": false
}
```

- 用 `E:\VScode\Microsoft VS Code\bin\code.cmd -r "D:\作业\<任务>\qN.py"` 打开文件，抓 VSCode 窗口截图。
- 执行 `python scripts/crop_code_screenshot.py raw_qN.png screenshots\qN.png`；脚本按背景色 `(18,19,21)` 检测非背景 bbox 并裁剪，避开侧栏边线。
- 截完删除临时 `.vscode` 与临时目录；恢复默认后不影响用户编辑器。

### 4.2 运行结果

- turtle：`subprocess.Popen([sys.executable, 'q1.py'], cwd=folder, creationflags=CREATE_NO_WINDOW)` 启动，EnumWindows 找 `turtle.title()` 窗口，`GetClientRect` + `ClientToScreen` + PIL ImageGrab 截客户区，按非白色 bbox 裁剪。
- wordcloud：`WordCloud(font_path="C:/Windows/Fonts/msyh.ttc", background_color="white", ...)` 直接 `to_file()`。
- 文字结果：用段落文字追加在代码截图后，以 `<p>运行结果：</p>` 分隔。
- Git Bash 下验证中文输出的 Python 时加 `PYTHONIOENCODING=utf-8`。

## 5. 多科目作业与缓存格式

- 作业不绑定科目：先读题干要求，按题型选择作答方式。代码题才使用编程口径（初学者风格、无注释、本地执行验证、VSCode 纯代码截图）；物理/数学/英语/专业课等按学生作业习惯写计算过程、分点答案或直接填答案。
- 题目要求「提交代码和运行结果」时，代码截图 + 实际结果图/文字；不要终端运行截图。
- `questions.json` 示例结构：

```json
[
  {
    "num": 1,
    "stem": "1. (简答题) ...",
    "options": [{"letter": "A", "text": "..."}],
    "attachments": [{"filename": "point_data.txt", "saved": "D:\下载\point_data.txt"}]
  }
]
```

- `answers.json` 示例结构：

```json
[
  {"num": 1, "answer": "A", "word": "diminish", "note": "diminish the gap 缩小差距"}
]
```
