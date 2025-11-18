"""Deterministic DBSCAN clustering for filtered radar point clouds."""

from __future__ import annotations

from math import dist

from qvet_demo.perception.radar.models import RadarCluster, RadarPoint


class RadarDbscan:
    def __init__(
        self,
        *,
        epsilon_meters: float = 1.2,
        minimum_points: int = 3,
        minimum_snr_db: float = 5.0,
        minimum_height_meters: float = 0.1,
        maximum_range_meters: float = 180.0,
    ) -> None:
        if epsilon_meters <= 0.0 or minimum_points <= 0:
            raise ValueError("epsilon_meters and minimum_points must be positive")
        self._epsilon = epsilon_meters
        self._minimum_points = minimum_points
        self._minimum_snr = minimum_snr_db
        self._minimum_height = minimum_height_meters
        self._maximum_range = maximum_range_meters

    def _filter(
        self, points: tuple[RadarPoint, ...] | list[RadarPoint]
    ) -> tuple[RadarPoint, ...]:
        return tuple(
            point
            for point in points
            if point.snr_db >= self._minimum_snr
            and point.range_m <= self._maximum_range
            and point.cartesian[2] >= self._minimum_height
        )

    def cluster(
        self, points: tuple[RadarPoint, ...] | list[RadarPoint]
    ) -> tuple[RadarCluster, ...]:
        filtered = self._filter(points)
        if not filtered:
            return ()
        coordinates = tuple(point.cartesian for point in filtered)
        labels = [-1] * len(filtered)
        visited = [False] * len(filtered)
        cluster_id = 0

        def neighbors(index: int) -> list[int]:
            origin = coordinates[index]
            return [
                candidate
                for candidate, coordinate in enumerate(coordinates)
                if dist(origin, coordinate) <= self._epsilon
            ]

        for index in range(len(filtered)):
            if visited[index]:
                continue
            visited[index] = True
            seeds = neighbors(index)
            if len(seeds) < self._minimum_points:
                continue
            labels[index] = cluster_id
            queued = list(seeds)
            queued_set = set(seeds)
            cursor = 0
            while cursor < len(queued):
                candidate = queued[cursor]
                cursor += 1
                if not visited[candidate]:
                    visited[candidate] = True
                    candidate_neighbors = neighbors(candidate)
                    if len(candidate_neighbors) >= self._minimum_points:
                        for neighbor in candidate_neighbors:
                            if neighbor not in queued_set:
                                queued.append(neighbor)
                                queued_set.add(neighbor)
                if labels[candidate] == -1:
                    labels[candidate] = cluster_id
            cluster_id += 1

        results: list[RadarCluster] = []
        for label in range(cluster_id):
            members = [
                point
                for point, point_label in zip(filtered, labels)
                if point_label == label
            ]
            if len(members) < self._minimum_points:
                continue
            xyz = [point.cartesian for point in members]
            xs, ys, zs = zip(*xyz)
            count = len(members)
            results.append(
                RadarCluster(
                    cluster_id=label,
                    centroid_x=sum(xs) / count,
                    centroid_y=sum(ys) / count,
                    centroid_z=sum(zs) / count,
                    radial_velocity_mps=sum(
                        point.radial_velocity_mps for point in members
                    )
                    / count,
                    mean_rcs_dbsm=sum(point.rcs_dbsm for point in members) / count,
                    mean_snr_db=sum(point.snr_db for point in members) / count,
                    extent_x=max(xs) - min(xs),
                    extent_y=max(ys) - min(ys),
                    extent_z=max(zs) - min(zs),
                    point_count=count,
                )
            )
        return tuple(results)
