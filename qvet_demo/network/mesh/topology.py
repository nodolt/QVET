"""Typed graph models for grids, arterials, and irregular city networks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite, isqrt
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class IntersectionNode:
    node_id: str
    x_m: float
    y_m: float
    inbound_lanes: int = 4
    outbound_lanes: int = 4

    def __post_init__(self) -> None:
        if not self.node_id or not isfinite(self.x_m) or not isfinite(self.y_m):
            raise ValueError("intersection identity and coordinates must be valid")
        if self.inbound_lanes <= 0 or self.outbound_lanes <= 0:
            raise ValueError("intersection lane counts must be positive")


@dataclass(frozen=True, slots=True)
class CorridorSegment:
    segment_id: str
    source_node_id: str
    destination_node_id: str
    length_m: float
    lane_count: int
    lane_capacity: int
    speed_limit_kph: float

    def __post_init__(self) -> None:
        if (
            not self.segment_id
            or not self.source_node_id
            or not self.destination_node_id
        ):
            raise ValueError("segment identity must not be empty")
        if self.source_node_id == self.destination_node_id:
            raise ValueError("segment endpoints must be distinct")
        if self.length_m <= 0.0 or not isfinite(self.length_m):
            raise ValueError("segment length must be finite and positive")
        if self.lane_count <= 0 or self.lane_capacity <= 0:
            raise ValueError("segment lane properties must be positive")
        if self.speed_limit_kph <= 0.0 or not isfinite(self.speed_limit_kph):
            raise ValueError("speed limit must be finite and positive")

    @property
    def travel_time_seconds(self) -> float:
        return self.length_m / (self.speed_limit_kph / 3.6)


class CityGraph:
    def __init__(
        self,
        nodes: Mapping[str, IntersectionNode],
        segments: tuple[CorridorSegment, ...],
    ) -> None:
        if not nodes:
            raise ValueError("city graph requires at least one node")
        node_copy = dict(nodes)
        adjacency: dict[str, set[str]] = {node_id: set() for node_id in node_copy}
        segment_index: dict[tuple[str, str], CorridorSegment] = {}
        for segment in segments:
            if (
                segment.source_node_id not in node_copy
                or segment.destination_node_id not in node_copy
            ):
                raise ValueError("segment references an unknown node")
            key = (segment.source_node_id, segment.destination_node_id)
            if key in segment_index:
                raise ValueError(f"duplicate directed segment: {key}")
            segment_index[key] = segment
            adjacency[segment.source_node_id].add(segment.destination_node_id)
        self.nodes: Mapping[str, IntersectionNode] = MappingProxyType(node_copy)
        self.segments = segments
        self._adjacency = {
            node_id: tuple(sorted(neighbors))
            for node_id, neighbors in adjacency.items()
        }
        self._segment_index = segment_index

    def neighbors(self, node_id: str) -> tuple[str, ...]:
        try:
            return self._adjacency[node_id]
        except KeyError as exc:
            raise KeyError(f"unknown node: {node_id}") from exc

    def segment(self, source: str, destination: str) -> CorridorSegment:
        try:
            return self._segment_index[(source, destination)]
        except KeyError as exc:
            raise KeyError(f"unknown segment: {source}->{destination}") from exc

    @classmethod
    def grid(
        cls,
        node_count: int,
        *,
        spacing_m: float = 120.0,
        lane_count: int = 2,
        lane_capacity: int = 36,
        speed_limit_kph: float = 50.0,
    ) -> CityGraph:
        side = isqrt(node_count)
        if side * side != node_count or node_count < 4:
            raise ValueError("grid node_count must be a square of at least four")
        nodes = {
            f"NODE-{index + 1:02d}": IntersectionNode(
                f"NODE-{index + 1:02d}",
                float(index % side) * spacing_m,
                float(index // side) * spacing_m,
            )
            for index in range(node_count)
        }
        roads: list[tuple[str, str]] = []
        for row in range(side):
            for column in range(side):
                index = row * side + column + 1
                source = f"NODE-{index:02d}"
                if column + 1 < side:
                    roads.append((source, f"NODE-{index + 1:02d}"))
                if row + 1 < side:
                    roads.append((source, f"NODE-{index + side:02d}"))
        return cls._from_bidirectional_roads(
            nodes,
            roads,
            length_m=spacing_m,
            lane_count=lane_count,
            lane_capacity=lane_capacity,
            speed_limit_kph=speed_limit_kph,
        )

    @classmethod
    def arterial(
        cls,
        node_count: int,
        *,
        spacing_m: float = 250.0,
        lane_count: int = 3,
        lane_capacity: int = 48,
        speed_limit_kph: float = 50.0,
    ) -> CityGraph:
        if node_count < 2:
            raise ValueError("arterial requires at least two nodes")
        nodes = {
            f"NODE-{index + 1:02d}": IntersectionNode(
                f"NODE-{index + 1:02d}", float(index) * spacing_m, 0.0
            )
            for index in range(node_count)
        }
        roads = tuple(
            (f"NODE-{index:02d}", f"NODE-{index + 1:02d}")
            for index in range(1, node_count)
        )
        return cls._from_bidirectional_roads(
            nodes,
            roads,
            length_m=spacing_m,
            lane_count=lane_count,
            lane_capacity=lane_capacity,
            speed_limit_kph=speed_limit_kph,
        )

    @classmethod
    def irregular(
        cls,
        *,
        nodes: tuple[tuple[str, float, float], ...],
        roads: tuple[tuple[str, str, float, int, int], ...],
        speed_limit_kph: float = 50.0,
    ) -> CityGraph:
        node_map = {
            node_id: IntersectionNode(node_id, x_m, y_m) for node_id, x_m, y_m in nodes
        }
        segments: list[CorridorSegment] = []
        for source, destination, length_m, lane_count, lane_capacity in roads:
            for start, end in ((source, destination), (destination, source)):
                segments.append(
                    CorridorSegment(
                        f"{start}->{end}",
                        start,
                        end,
                        length_m,
                        lane_count,
                        lane_capacity,
                        speed_limit_kph,
                    )
                )
        return cls(node_map, tuple(segments))

    @classmethod
    def _from_bidirectional_roads(
        cls,
        nodes: Mapping[str, IntersectionNode],
        roads: tuple[tuple[str, str], ...] | list[tuple[str, str]],
        *,
        length_m: float,
        lane_count: int,
        lane_capacity: int,
        speed_limit_kph: float,
    ) -> CityGraph:
        segments = tuple(
            CorridorSegment(
                f"{start}->{end}",
                start,
                end,
                length_m,
                lane_count,
                lane_capacity,
                speed_limit_kph,
            )
            for source, destination in roads
            for start, end in ((source, destination), (destination, source))
        )
        return cls(nodes, segments)
