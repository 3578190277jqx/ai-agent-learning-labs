import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** 教学用模拟数据：不是数据库，也没有连接模型或原实验室系统。 */
public class EquipmentTools {
    public static class Equipment {
        private final long id;
        private final String name;
        private final boolean underRepair;

        public Equipment(long id, String name, boolean underRepair) {
            this.id = id;
            this.name = name;
            this.underRepair = underRepair;
        }

        public long getId() { return id; }
        public String getName() { return name; }
    }

    private static class Reservation {
        private final long equipmentId;
        private final LocalDateTime start;
        private final LocalDateTime end;

        private Reservation(long equipmentId, String start, String end) {
            this.equipmentId = equipmentId;
            this.start = LocalDateTime.parse(start);
            this.end = LocalDateTime.parse(end);
        }
    }

    private final List<Equipment> equipment = Arrays.asList(
            new Equipment(12, "数字示波器 A", false),
            new Equipment(13, "数字示波器 B", true));

    private final List<Reservation> reservations = Arrays.asList(
            new Reservation(12, "2026-10-14T15:00", "2026-10-14T17:00"),
            new Reservation(12, "2026-10-14T18:00", "2026-10-14T19:00"));

    public List<Equipment> searchEquipment(String keyword) {
        if (keyword == null || keyword.trim().isEmpty()) {
            throw new IllegalArgumentException("设备关键词不能为空");
        }
        List<Equipment> matches = new ArrayList<>();
        for (Equipment item : equipment) {
            if (item.name.contains(keyword.trim())) {
                matches.add(item);
            }
        }
        return matches;
    }

    public AvailabilityResult checkAvailability(long equipmentId,
            LocalDateTime startTime, LocalDateTime endTime) {
        // 1. 先检查自己的起止时间。
        if (startTime == null || endTime == null || !startTime.isBefore(endTime)) {
            return new AvailabilityResult(false, "开始时间必须早于结束时间");
        }

        // 2. 从后端数据获取设备状态，不接收模型传入的状态。
        Equipment found = null;
        for (Equipment item : equipment) {
            if (item.id == equipmentId) {
                found = item;
                break;
            }
        }
        if (found == null) {
            return new AvailabilityResult(false, "设备不存在");
        }
        if (found.underRepair) {
            return new AvailabilityResult(false, "设备维修中");
        }

        // 3. 检查所有有效预约。约定允许首尾相接，不设置清理间隔。
        for (Reservation booked : reservations) {
            if (booked.equipmentId != equipmentId) {
                continue;
            }
            boolean hasConflict = startTime.isBefore(booked.end)
                    && endTime.isAfter(booked.start);
            if (hasConflict) {
                return new AvailabilityResult(false,
                        "与已有预约冲突：" + booked.start + " 至 " + booked.end);
            }
        }
        return new AvailabilityResult(true, "该时段可以提交预约申请");
    }
}
