# Mini Claude Code

这是一个用于学习 Coding Agent 原理的实践项目。

本项目参考 [shareAI-lab/learn-claude-code](https://github.com/shareAI-lab/learn-claude-code)，不直接复制完整实现，而是从一个空的 `agent.py` 开始，按照学习进度手动实现 Claude Code 的核心机制。

## 实现方式

- 始终维护同一个 `agent.py`，不为每个阶段复制一套代码。
- 每次只增加一个核心能力，例如 Agent Loop、Tool Use、Permission、Hooks、Todo、Subagent、Skills、上下文压缩、Memory 和 Task System。
- 每完成一个小阶段，都先运行并观察数据流，再提交到 Git。
- 使用 Git 历史保留每个阶段的代码，方便比较、复习和回退。

## Commit 规范

提交标题统一使用下面的格式：

```text
<type>: <comment>
```

常用类型：

- `feat:` 新增功能。
- `fix:` 修复问题。
- `docs:` 修改文档。
- `refactor:` 重构代码，但不改变已有功能。
- `test:` 添加或修改测试。
- `chore:` 项目配置、依赖或其他维护工作。

示例：

```text
feat: add basic agent loop
fix: handle empty tool result
docs: explain message data flow
refactor: extract tool execution function
test: add task dependency checks
chore: update gitignore
```
