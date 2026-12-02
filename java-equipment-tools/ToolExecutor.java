import java.time.LocalDateTime;
import java.time.format.DateTimeParseException;
import java.util.Map;

/** 第二课：把工具名称和字符串参数转换成一次 Java 方法调用。 */
public class ToolExecutor {
    private final EquipmentTools tools;

    public ToolExecutor(EquipmentTools tools) {
        this.tools = tools;
    }

    public AvailabilityResult execute(String toolName, Map<String, String> arguments) {
        // 只允许执行明确支持的工具；不根据任意名称反射调用方法。
        if (!"checkAvailability".equals(toolName)) {
            throw new IllegalArgumentException("不支持的工具：" + toolName);
        }

        // 外部输入是字符串，要检查缺失值并转换成 Java 类型。
        String idText = required(arguments, "equipmentId");
        String startText = required(arguments, "startTime");
        String endText = required(arguments, "endTime");

        long equipmentId;
        try {
            equipmentId = Long.parseLong(idText);
        } catch (NumberFormatException exception) {
            throw new IllegalArgumentException("equipmentId 必须是整数");
        }
        if (equipmentId <= 0) {
            throw new IllegalArgumentException("equipmentId 必须大于 0");
        }

        LocalDateTime startTime;
        LocalDateTime endTime;
        try {
            startTime = LocalDateTime.parse(startText);
            endTime = LocalDateTime.parse(endText);
        } catch (DateTimeParseException exception) {
            throw new IllegalArgumentException("时间格式应类似 2026-10-14T14:00:00");
        }

        // 参数准备好之后，调用第一课的方法。业务检查仍由工具完成。
        return tools.checkAvailability(equipmentId, startTime, endTime);
    }

    private String required(Map<String, String> arguments, String key) {
        String value = arguments == null ? null : arguments.get(key);
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException("缺少参数：" + key);
        }
        return value.trim();
    }
}
