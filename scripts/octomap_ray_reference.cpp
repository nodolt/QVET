// Offline reference for QVETRAY1 batches on a one-metre grid.
#include <octomap/OcTree.h>

#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace {
using Row = std::array<double, 7>;

template <typename UInt>
UInt read_integer() {
    UInt result = 0;
    for (std::size_t i = 0; i < sizeof(UInt); ++i) {
        const int byte = std::cin.get();
        if (byte == EOF) throw std::runtime_error("truncated batch");
        result |= static_cast<UInt>(byte) << (8 * i);
    }
    return result;
}

Row read_row() {
    Row row{};
    for (double& value : row) value = std::bit_cast<double>(read_integer<std::uint64_t>());
    return row;
}

octomap::point3d point(const Row& row, std::size_t offset) {
    return {static_cast<float>(row[offset]), static_cast<float>(row[offset + 1]),
            static_cast<float>(row[offset + 2])};
}

void run() {
    std::array<char, 8> magic{};
    if (!std::cin.read(magic.data(), magic.size()) || std::string_view(magic.data(), 8) != "QVETRAY1") {
        throw std::runtime_error("unsupported batch");
    }
    const auto rays = read_integer<std::uint32_t>();
    const auto width = read_integer<std::uint32_t>();
    if (rays > 20000 || width == 0 || width > 256 || rays * width > 2000000) {
        throw std::runtime_error("batch exceeds limits");
    }
    std::vector<octomap::point3d> queries;
    queries.reserve(width);
    for (std::uint32_t i = 0; i < width; ++i) {
        const auto row = read_row();
        for (std::size_t axis = 0; axis < 3; ++axis) {
            const auto low = row[axis];
            if (!std::isfinite(low) || std::abs(low) >= 32000 || std::floor(low) != low ||
                row[axis + 3] != low + 1) {
                throw std::runtime_error("reference requires one-metre aligned targets");
            }
        }
        queries.push_back((point(row, 0) + point(row, 3)) * 0.5F);
    }
    octomap::OcTree map(1.0);
    octomap::KeySet free_cells, occupied_cells;
    octomap::KeyRay traversed;
    for (std::uint32_t i = 0; i < rays; ++i) {
        const auto ray = read_row();
        if (ray[6] != 1) continue;
        bool usable = true;
        for (std::size_t axis = 0; axis < 6; ++axis) {
            usable = usable && std::isfinite(ray[axis]) && std::abs(ray[axis]) < 32000;
        }
        if (!usable) continue;
        const auto origin = point(ray, 0), hit = point(ray, 3);
        const auto range = (hit - origin).norm();
        if (range < 0.3 || range > 80.0 || !map.computeRayKeys(origin, hit, traversed)) continue;
        free_cells.insert(traversed.begin(), traversed.end());
        occupied_cells.insert(map.coordToKey(hit));
    }
    if (std::cin.get() != EOF) throw std::runtime_error("trailing batch bytes");
    for (const auto& key : free_cells) {
        if (occupied_cells.find(key) == occupied_cells.end()) map.updateNode(key, false, true);
    }
    for (const auto& key : occupied_cells) map.updateNode(key, true, true);
    for (const auto& query : queries) {
        const auto* node = map.search(query);
        std::cout.put(node == nullptr ? 0 : map.isNodeOccupied(node) ? 1 : 2);
    }
    if (!std::cout) throw std::runtime_error("reference write failed");
}
}

int main() {
    try {
        run();
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
