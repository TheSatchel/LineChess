from collections import defaultdict


def longest_chain(lines):
    """在同色端点图中找最长线链，每条线最多计一次。"""
    neighbors = defaultdict(set)
    for line in lines:
        neighbors[line.start].add(line.end)
        neighbors[line.end].add(line.start)

    remaining = set(neighbors)
    best = 0
    while remaining:
        start = remaining.pop()
        vertices = [start]
        for point in vertices:
            for other in neighbors[point]:
                if other in remaining:
                    remaining.remove(other)
                    vertices.append(other)

        edge_count = sum(len(neighbors[v]) for v in vertices) // 2
        if edge_count <= best:
            continue
        odd = [v for v in vertices if len(neighbors[v]) % 2]
        if len(odd) <= 2:
            # 欧拉迹能恰好走过整块棋形中的每条线。
            length = edge_count
        elif edge_count == len(vertices) - 1:
            endpoint, _ = _farthest(start, neighbors)
            _, length = _farthest(endpoint, neighbors)
        else:
            length = _branched_length(vertices, neighbors)
        best = max(best, length)
    return best


def _farthest(start, neighbors):
    """树上的最长路线是直径，两遍遍历即可取到。"""
    queue = [(start, None, 0)]
    for vertex, parent, distance in queue:
        for adjacent in neighbors[vertex]:
            if adjacent != parent:
                queue.append((adjacent, vertex, distance + 1))
    return queue[-1][0], queue[-1][2]


def _branched_length(vertices, neighbors):
    # 最长开放迹的端点没有未用邻边，否则还可延长；端点必为奇度点。
    # 因此二度点链只能整段走过，可以缩成一条带权边。
    hubs = {v: i for i, v in enumerate(v for v in vertices if len(neighbors[v]) != 2)}
    graph = [[] for _ in hubs]
    visited = set()
    edges = {}
    for origin, index in hubs.items():
        for neighbor in neighbors[origin]:
            key = frozenset((origin, neighbor))
            if key in visited:
                continue
            previous, vertex = origin, neighbor
            weight = 1
            visited.add(key)
            while vertex not in hubs:
                a, b = neighbors[vertex]
                next_vertex = b if a == previous else a
                visited.add(frozenset((vertex, next_vertex)))
                previous, vertex = vertex, next_vertex
                weight += 1
            other = hubs[vertex]
            bit = 1 << len(edges)
            edges[bit] = (index, other, weight)
            graph[index].append((bit, other, weight))
            if index != other:
                graph[other].append((bit, index, weight))

    best = 0
    visited_masks = set()

    def search(available):
        nonlocal best
        if not available or available in visited_masks:
            return
        visited_masks.add(available)
        root = edges[available & -available][0]
        vertices = [root]
        seen_vertices = {root}
        odd_degree = {}
        reachable = 0
        total = 0
        for vertex in vertices:
            degree = 0
            for bit, other, weight in graph[vertex]:
                if not available & bit:
                    continue
                degree += 2 if other == vertex else 1
                if not reachable & bit:
                    reachable |= bit
                    total += weight
                if other not in seen_vertices:
                    seen_vertices.add(other)
                    vertices.append(other)
            if degree % 2:
                odd_degree[vertex] = degree

        if reachable != available:
            search(available ^ reachable)
        if len(odd_degree) <= 2:
            best = max(best, total)
            return

        # 每删一条边最多消去两个奇点，至少得留下两个或更少的奇点才能一笔走完。
        upper = total - (len(odd_degree) // 2 - 1)
        if upper <= best:
            return

        # 任取三个奇点，其中至少一个必须改变奇偶性；它必有一条非自环边被舍弃。
        # 枚举这些删法即可覆盖全部候选线链，不必枚举每一条线的行走顺序。
        choices = set()
        for vertex in sorted(odd_degree, key=odd_degree.get)[:3]:
            choices.update(bit for bit, other, _ in graph[vertex]
                           if reachable & bit and vertex != other)

        def removal_order(bit):
            a, b, weight = edges[bit]
            return weight, -(int(a in odd_degree) + int(b in odd_degree))

        for bit in sorted(choices, key=removal_order):
            search(reachable ^ bit)
            if best >= upper:
                break

    search((1 << len(edges)) - 1)
    return best
