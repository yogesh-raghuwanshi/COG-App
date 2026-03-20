"""
Center of Gravity (COG) Optimization Engine
Implements weighted k-means clustering for supply chain network optimization.
"""

import numpy as np
from math import radians, cos, sin, asin, sqrt


def haversine(lat1, lon1, lat2, lon2):
    """Great-circle distance in km between two geographic points."""
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 6371 * 2 * asin(sqrt(a))


def weighted_centroid(points, weights):
    """Compute the weighted centroid of a set of (lat, lon) points."""
    total = weights.sum()
    if total == 0:
        return points.mean(axis=0)
    return (points.T * weights).sum(axis=1) / total


def kmeans_pp_init(points, weights, k, rng):
    """Weighted k-means++ initialization for better convergence."""
    n = len(points)
    idx = rng.choice(n, p=weights / weights.sum())
    centers = [points[idx]]

    for _ in range(1, k):
        dists = np.array([
            min(haversine(p[0], p[1], c[0], c[1]) for c in centers)
            for p in points
        ])
        weighted_dists = dists ** 2 * weights
        prob = weighted_dists / weighted_dists.sum()
        idx = rng.choice(n, p=prob)
        centers.append(points[idx])

    return np.array(centers)


def assign_clusters(points, centers):
    """Assign each point to the nearest center using haversine distance."""
    n = len(points)
    k = len(centers)
    assignments = np.zeros(n, dtype=int)
    distances = np.zeros(n)

    for i in range(n):
        best_dist = float('inf')
        best_j = 0
        for j in range(k):
            d = haversine(points[i, 0], points[i, 1],
                          centers[j, 0], centers[j, 1])
            if d < best_dist:
                best_dist = d
                best_j = j
        assignments[i] = best_j
        distances[i] = best_dist

    return assignments, distances


def weighted_kmeans(points, weights, k, max_iter=200, n_restarts=5, seed=42):
    """
    Weighted k-means clustering using haversine distance.
    Returns (centers, assignments, distances, total_cost).
    """
    rng = np.random.RandomState(seed)
    best_cost = float('inf')
    best_result = None

    for _ in range(n_restarts):
        centers = kmeans_pp_init(points, weights, k, rng)

        for _ in range(max_iter):
            assignments, distances = assign_clusters(points, centers)

            new_centers = np.zeros_like(centers)
            for j in range(k):
                mask = assignments == j
                if mask.sum() == 0:
                    new_centers[j] = centers[j]
                    continue
                new_centers[j] = weighted_centroid(points[mask], weights[mask])

            if np.allclose(centers, new_centers, atol=1e-7):
                break
            centers = new_centers

        assignments, distances = assign_clusters(points, centers)
        total_cost = (weights * distances).sum()

        if total_cost < best_cost:
            best_cost = total_cost
            best_result = (centers.copy(), assignments.copy(),
                           distances.copy(), total_cost)

    return best_result


def run_cog_optimization(locations, flows, num_cogs):
    """
    Main optimization entry point.

    Parameters
    ----------
    locations : list[dict]
        Each dict has keys: id, name, type, latitude, longitude
    flows : list[dict]
        Each dict has keys: origin_id, destination_id, volume, product
    num_cogs : int
        Number of COG sites to solve for.

    Returns
    -------
    dict with keys:
        cog_sites      – list of optimized COG locations
        assignments    – mapping of demand points to COG sites
        optimized_flows – new flows through COG sites
        summary        – cost summary statistics
    """
    loc_map = {loc['id']: loc for loc in locations}

    volume_by_loc = {}
    for f in flows:
        for lid in (f['origin_id'], f['destination_id']):
            volume_by_loc[lid] = volume_by_loc.get(lid, 0) + f['volume']

    demand_ids = []
    supply_ids = []
    for loc in locations:
        lt = loc['type'].lower()
        if lt in ('customer', 'demand'):
            demand_ids.append(loc['id'])
        elif lt in ('supplier', 'supply', 'plant', 'factory'):
            supply_ids.append(loc['id'])

    target_ids = demand_ids if demand_ids else [l['id'] for l in locations]

    if not target_ids:
        raise ValueError("No demand/customer locations found in the data.")

    points = np.array([[loc_map[lid]['latitude'], loc_map[lid]['longitude']]
                        for lid in target_ids])
    weights = np.array([volume_by_loc.get(lid, 1.0) for lid in target_ids])

    if weights.sum() == 0:
        weights = np.ones(len(weights))

    actual_k = min(num_cogs, len(points))
    centers, assignments, distances, total_cost = weighted_kmeans(
        points, weights, actual_k
    )

    # Build COG site records
    cog_sites = []
    for j in range(actual_k):
        mask = assignments == j
        cluster_volume = weights[mask].sum()
        cluster_ids = [target_ids[i] for i in range(len(target_ids)) if mask[i]]
        cog_sites.append({
            'id': f'COG_{j + 1}',
            'name': f'COG Site {j + 1}',
            'type': 'COG',
            'latitude': float(centers[j, 0]),
            'longitude': float(centers[j, 1]),
            'assigned_locations': cluster_ids,
            'total_volume': float(cluster_volume),
        })

    # Build assignment map: demand location -> COG site
    assignment_map = {}
    for i, lid in enumerate(target_ids):
        assignment_map[lid] = f'COG_{assignments[i] + 1}'

    # Build optimized flows
    optimized_flows = []

    # Inbound flows: supplier -> COG
    cog_inbound = {}
    for f in flows:
        dest = f['destination_id']
        if dest in assignment_map:
            cog_id = assignment_map[dest]
            key = (f['origin_id'], cog_id, f.get('product', ''))
            cog_inbound[key] = cog_inbound.get(key, 0) + f['volume']

    for (origin, cog_id, product), vol in cog_inbound.items():
        if origin in loc_map:
            optimized_flows.append({
                'origin_id': origin,
                'destination_id': cog_id,
                'volume': vol,
                'product': product,
                'flow_type': 'inbound',
            })

    # Outbound flows: COG -> customer
    cog_outbound = {}
    for f in flows:
        dest = f['destination_id']
        if dest in assignment_map:
            cog_id = assignment_map[dest]
            key = (cog_id, dest, f.get('product', ''))
            cog_outbound[key] = cog_outbound.get(key, 0) + f['volume']

    for (cog_id, dest, product), vol in cog_outbound.items():
        optimized_flows.append({
            'origin_id': cog_id,
            'destination_id': dest,
            'volume': vol,
            'product': product,
            'flow_type': 'outbound',
        })

    # Cost comparison
    original_cost = 0
    original_lanes = 0
    for f in flows:
        o = loc_map.get(f['origin_id'])
        d = loc_map.get(f['destination_id'])
        if o and d:
            dist = haversine(o['latitude'], o['longitude'],
                             d['latitude'], d['longitude'])
            original_cost += f['volume'] * dist
            original_lanes += 1

    cog_loc_map = {c['id']: c for c in cog_sites}
    all_locs = {**loc_map, **cog_loc_map}
    optimized_cost = 0
    optimized_lanes = 0
    for f in optimized_flows:
        o = all_locs.get(f['origin_id'])
        d = all_locs.get(f['destination_id'])
        if o and d:
            dist = haversine(o['latitude'], o['longitude'],
                             d['latitude'], d['longitude'])
            optimized_cost += f['volume'] * dist
            optimized_lanes += 1

    # Average weighted distance from each demand point to its assigned COG
    avg_demand_to_cog = float((weights * distances).sum() / weights.sum()) \
        if weights.sum() > 0 else 0

    # Total volume flowing through the network
    total_volume = sum(f['volume'] for f in flows)

    summary = {
        'original_weighted_distance': round(original_cost, 2),
        'optimized_weighted_distance': round(optimized_cost, 2),
        'avg_demand_to_cog_km': round(avg_demand_to_cog, 1),
        'original_lanes': original_lanes,
        'optimized_lanes': optimized_lanes,
        'lane_reduction_pct': round(
            (1 - optimized_lanes / original_lanes) * 100, 1
        ) if original_lanes > 0 else 0,
        'total_volume': total_volume,
        'num_cog_sites': actual_k,
        'num_demand_points': len(target_ids),
        'num_supply_points': len(supply_ids),
    }

    return {
        'cog_sites': cog_sites,
        'assignments': assignment_map,
        'optimized_flows': optimized_flows,
        'summary': summary,
    }
