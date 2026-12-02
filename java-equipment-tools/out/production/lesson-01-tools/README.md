# 第一课 设备查询与预约时间检查

这是独立的教学原型，用模拟数据练习 Agent 工具的执行部分。
目前没有连接大模型、数据库或原系统，没有创建预约记录。

## 运行

在 PowerShell 中执行，需要 JDK 8 或以上：

```powershell
Set-Location 'E:\ai-agent study\lesson-01-tools'
javac -encoding UTF-8 AvailabilityResult.java EquipmentTools.java Lesson01.java
java '-Dfile.encoding=UTF-8' Lesson01
```

## 阅读顺序

1. `AvailabilityResult.java`：返回对象中的 boolean 和 String。
2. `Lesson01.java`：先调用工具，再用 `if` 判断返回结果。
3. `EquipmentTools.java`：模拟设备查询、设备状态检查、时间冲突检查。

已有预约固定为 2026-10-14 的 15:00～17:00 和 18:00～19:00。
这些日期是教学数据，不随当天日期变化；本课不检查是否为过去时间。
设备 12 可用，设备 13 维修中。

冲突公式：新开始 < 已有结束，并且新结束 > 已有开始。
允许首尾相接。必须检查所有预约，避开一条不代表避开全部。

五个演示场景的 available 依次应为 false、true、false、false、false。
其中第三个场景说明 17:00 之后仍可能撞上另一条预约。

## 你的练习

在 `Lesson01.main` 中再增加一个 `demonstrate` 调用，查询设备 12 的
2026-10-14 17:00～18:00。先预测输出，再编译运行验证。

## 后续连接模型时的变化

目前由 main 手工填写工具名称和参数。后续由模型提出结构化调用请求，
Java 校验后执行这些工具，再将结果发给模型解释。
正式业务还需接入身份权限、真实预约状态、时间规则和提交时的并发校验。

## 第二课 工具执行器

新增 `Lesson02.java` 和 `ToolExecutor.java`。
这也是教学原型：用 Map 模拟模型调用参数，不接入模型，不解析 JSON。

```powershell
Set-Location 'E:\ai-agent study\lesson-01-tools'
javac -encoding UTF-8 AvailabilityResult.java EquipmentTools.java ToolExecutor.java Lesson02.java
java '-Dfile.encoding=UTF-8' Lesson02
```

先读 Lesson02 的 main，再读 ToolExecutor 的 execute：
工具名称检查 → 必填参数检查 → 字符串转 Long 和 LocalDateTime → 调用业务方法。

运行依次展示：冲突、可预约、未知工具被拒绝、缺少结束时间、时间格式错误、设备 ID 格式错误。
工具成功执行后可能返回 available=false，这不代表调用执行失败。
调用请求被拒绝则没有完成可预约性检查。

练习：把第一个调用的 equipmentId 改为 13，其他代码不动。
预测调用是被拒绝，还是执行完成后返回不可预约，再运行验证。
