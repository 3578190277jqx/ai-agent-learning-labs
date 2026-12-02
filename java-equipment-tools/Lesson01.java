import java.time.LocalDateTime;

public class Lesson01 {
    public static void main(String[] args) {
        EquipmentTools tools = new EquipmentTools();
        System.out.println("查询：示波器");
        for (EquipmentTools.Equipment item : tools.searchEquipment("示波器")) {
            System.out.println("候选设备：" + item.getId() + " / " + item.getName());
        }

        // 第一个场景对应我们刚才讨论的 14:00～16:00。
        demonstrate(tools, 12, "2026-10-14T14:00", "2026-10-14T16:00");
        demonstrate(tools, 12, "2026-10-14T13:00", "2026-10-14T15:00");
        demonstrate(tools, 12, "2026-10-14T17:00", "2026-10-14T18:30");
        demonstrate(tools, 13, "2026-10-14T13:00", "2026-10-14T15:00");
        demonstrate(tools, 12, "2026-10-14T16:00", "2026-10-14T14:00");
    }

    private static void demonstrate(EquipmentTools tools, long equipmentId,
            String start, String end) {
        AvailabilityResult result = tools.checkAvailability(equipmentId,
                LocalDateTime.parse(start), LocalDateTime.parse(end));
        System.out.println("\n检查设备 " + equipmentId + "：" + start + " 至 " + end);
        System.out.println("available = " + result.isAvailable());

        // 这就是你说的：调用方法之后，再执行 if 判断。
        if (result.isAvailable()) {
            System.out.println("展示确认信息，等待用户确认；本练习不提交预约。");
        } else {
            System.out.println("无法预约：" + result.getReason());
        }
    }
}
