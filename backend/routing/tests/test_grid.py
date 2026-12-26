from routing.domain.grid import build_corridor_grid


def test_build_corridor_grid_bounds_and_row_major_north_to_south():
    route_1 = [(41.8781, -87.6298), (41.2565, -95.9345), (39.7392, -104.9903)]
    route_2 = [(41.8781, -87.6298), (39.0997, -94.5786), (39.7392, -104.9903)]
    grid = build_corridor_grid([route_1, route_2], max_points=96)

    min_lon, min_lat, max_lon, max_lat = grid.bbox
    assert min_lon < -104.9903
    assert max_lon > -87.6298
    assert min_lat < 39.0997
    assert max_lat > 41.8781

    assert len(grid.points) == grid.rows * grid.cols
    assert grid.rows * grid.cols <= 96
    assert len(grid.corridor_weights) == len(grid.points)
    # Row 0 is north of last row
    assert grid.points[0].lat > grid.points[-1].lat
    # Points on corridor have weight 1.0
    assert max(grid.corridor_weights) == 1.0
