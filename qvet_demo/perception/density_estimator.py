"""Traffic density / occupancy labels from visible vehicle counts."""


def density_label(vehicle_count: int) -> str:
    """Legacy alias  -  occupancy in the counting zone."""
    return occupancy_label(vehicle_count)


def occupancy_label(vehicle_count: int) -> str:
    """How crowded the ROI is right now (not flow rate)."""
    if vehicle_count >= 12:
        return "high"
    if vehicle_count >= 5:
        return "medium"
    return "low"
