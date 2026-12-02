# rAthena 文档发布

将已校对的中文 Markdown 转为静态 HTML，沿用网站公共样式。页面位于 `docs/01-developer/01-docs/rathena/`；总入口和分类卡片同步生成到首页，与“开发者资料”同级。

```powershell
python -m pip install -r tools/requirements-docs.txt
python tools/build-rathena-docs.py ../casual-ro-server-docker/docs/03_rathena
python tools/validate-rathena-docs.py ../casual-ro-server-docker/docs/03_rathena
python -m http.server 8080 --directory docs
```

访问 `http://localhost:8080/index.html?category=rathena`。GitHub Pages 使用 `docs` 为发布目录即可；`.nojekyll` 让生成的 HTML 及原文附件按原文件发布，无需服务器或在线 Markdown 转换。

生成器保留原有章节锚点、目录、命令索引、署名、代码及表格，将译文间链接映射到 HTML；原文、NPC 示例、模型和 YAML / SQL 模板按原始字节复制。正文检索使用同目录的静态 `search-index.json`，结果包含章节锚点；页面自身的阅读和导航不依赖该索引加载成功。

原 TXT 中的单格 ASCII 章节框按标题输出，避免显示成空表格；译文中的列表编号恢复为 Markdown 列表语法。数据表保留正常列布局，窄屏通过外层容器滚动，表格内的代码语法不会按单词拆行。这些显示修复不修改源文档和代码示例。

`build-manifest.json` 记录每页源文档及输出摘要、附件摘要，便于同步校验。重新运行会更新已生成的页面和首页分类；源索引变更时需同时检查页面数量断言和被移除的旧页面。
