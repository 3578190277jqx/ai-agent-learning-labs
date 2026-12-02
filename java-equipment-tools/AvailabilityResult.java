/** 工具返回的查询结果。available=true 表示查询时该时段可预约。 */
public class AvailabilityResult {
    private final boolean available;
    private final String reason;

    public AvailabilityResult(boolean available, String reason) {
        this.available = available;
        this.reason = reason;
    }

    public boolean isAvailable() {
        return available;
    }

    public String getReason() {
        return reason;
    }
}
