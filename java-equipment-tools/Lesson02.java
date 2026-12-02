import java.util.LinkedHashMap;
import java.util.Map;

public class Lesson02 {
    public static void main(String[] args) {
        ToolExecutor executor = new ToolExecutor(new EquipmentTools());

        // 模拟模型提出的调用请求：工具名称 + 参数。
        // 用 Map 表示参数；本课还没有接入模型或解析 JSON。
        Map<String, String> arguments = new LinkedHashMap<>();
        arguments.put("equipmentId", "12");
        arguments.put("startTime", "2026-10-14T14:00:00");
        arguments.put("endTime", "2026-10-14T16:00:00");
        demonstrate(executor, "checkAvailability", arguments);

        // 改变参数，同一个执行器可以执行另一条请求。
        arguments.put("startTime", "2026-10-14T17:00:00");
        arguments.put("endTime", "2026-10-14T18:00:00");
        demonstrate(executor, "checkAvailability", arguments);

        // 即使外部请求指定其他方法，也不会执行。
        demonstrate(executor, "deleteEquipment", arguments);

        // 模型也可能漏填参数或填写错误，程序需要处理这些情况。
        arguments.remove("endTime");
        demonstrate(executor, "checkAvailability", arguments);
        arguments.put("endTime", "明天下午");
        demonstrate(executor, "checkAvailability", arguments);
        arguments.put("endTime", "2026-10-14T18:00:00");
        arguments.put("equipmentId", "不是整数");
        demonstrate(executor, "checkAvailability", arguments);
    }

    private static void demonstrate(ToolExecutor executor, String toolName,
            Map<String, String> arguments) {
        System.out.println("\n调用请求：" + toolName + " " + arguments);
        try {
            AvailabilityResult result = executor.execute(toolName, arguments);
            System.out.println("工具执行完成：available=" + result.isAvailable());
            System.out.println("返回给模型的原因：" + result.getReason());
        } catch (IllegalArgumentException exception) {
            // 调用失败和设备不可预约是两回事；参数有问题时没有完成业务检查。
            System.out.println("调用请求被拒绝：" + exception.getMessage());
        }
    }
}
