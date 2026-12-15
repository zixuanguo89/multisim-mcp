//! Geometry kernels. Python owns wire IDs, net semantics and editing.
use pyo3::prelude::*;
type Point = (f64, f64);
type Path = Vec<Point>;
type Rect = (f64, f64, f64, f64);
type Hit = (usize, f64, f64, f64, f64);
fn direction(a: Point, b: Point) -> (i8, i8) {
    let sign = |x: f64| (x > 0.) as i8 - (x < 0.) as i8;
    (sign(b.0 - a.0), sign(b.1 - a.1))
}
fn bounds(p: &[Point]) -> Rect {
    let (a, b) = (p[0], p[1]);
    (a.0.min(b.0), a.1.min(b.1), a.0.max(b.0), a.1.max(b.1))
}
fn intersection(a: Rect, b: Rect) -> Rect {
    (a.0.max(b.0), a.1.max(b.1), a.2.min(b.2), a.3.min(b.3))
}
#[pyfunction]
fn box_pairs(boxes: Vec<Rect>) -> Vec<(usize, usize, f64, f64)> {
    let mut out = vec![];
    for (i, &a) in boxes.iter().enumerate() {
        for (j, &b) in boxes.iter().enumerate().skip(i + 1) {
            let (x, y, r, u) = intersection(a, b);
            if r > x && u > y {
                out.push((i, j, r - x, u - y))
            }
        }
    }
    out
}
#[pyfunction]
fn score(path: Path) -> (usize, f64) {
    let mut last = None;
    let mut bends = 0;
    let mut length = 0.;
    for p in path.windows(2) {
        let d = direction(p[0], p[1]);
        if last.is_some_and(|prev| prev != d) {
            bends += 1
        }
        last = Some(d);
        length += (p[0].0 - p[1].0).abs() + (p[0].1 - p[1].1).abs();
    }
    (bends, length)
}
fn normalize(path: Path) -> Path {
    let mut out = vec![];
    for p in path {
        let n = out.len();
        if out.last() == Some(&p) {
            continue;
        }
        if n >= 2 && direction(out[n - 2], out[n - 1]) == direction(out[n - 1], p) {
            out.pop();
        }
        out.push(p);
    }
    out
}
#[pyfunction]
fn shifts(path: Path) -> Vec<Path> {
    let mut out = vec![];
    for i in 1..path.len().saturating_sub(2) {
        for delta in [-27., -18., -9., 9., 18., 27.] {
            let mut trial = path.clone();
            for p in &mut trial[i..i + 2] {
                if path[i].0 == path[i + 1].0 {
                    p.0 += delta
                } else {
                    p.1 += delta
                }
            }
            out.push(normalize(trial))
        }
    }
    out
}
struct Track {
    segments: Vec<Rect>,
    shared: Path,
    distinct: bool,
}
#[pyclass(frozen)]
struct Scene(Vec<Track>);
#[pymethods]
impl Scene {
    #[new]
    fn new(rows: Vec<(Path, Path, bool)>) -> Self {
        Self(
            rows.into_iter()
                .map(|(path, shared, distinct)| Track {
                    segments: path.windows(2).map(bounds).collect(),
                    shared,
                    distinct,
                })
                .collect(),
        )
    }
    // One boundary crossing per candidate. Reuse all fixed segment boxes.
    fn evaluate(&self, path: Path) -> (Vec<Hit>, f64) {
        let mut hits = vec![];
        let mut crowd = 0.;
        for a in path.windows(2).map(bounds) {
            for (i, t) in self.0.iter().enumerate() {
                for &b in &t.segments {
                    let (x, y, r, u) = intersection(a, b);
                    if t.distinct {
                        let dx = (a.0 - b.0).abs();
                        let dy = (a.1 - b.1).abs();
                        if a.0 == a.2 && b.0 == b.2 && dx > 0. && dx < 18. && u - y >= 36. {
                            crowd += u - y
                        }
                        if a.1 == a.3 && b.1 == b.3 && dy > 0. && dy < 18. && r - x >= 36. {
                            crowd += r - x
                        }
                    }
                    if x > r || y > u || (x == r && y == u && t.shared.contains(&(x, y))) {
                        continue;
                    }
                    hits.push((i, x, y, r, u));
                }
            }
        }
        (hits, crowd)
    }
}
// Cache the best incoming edge for each vertex. Preserve Python's (distance,u,v) ties.
#[pyfunction]
fn mst(points: Path) -> Vec<(usize, usize)> {
    let n = points.len();
    let mut used = vec![false; n];
    let mut best = vec![(f64::INFINITY, 0); n];
    let mut out = vec![];
    let mut u = 0;
    for _ in 1..n {
        used[u] = true;
        let (x, y) = points[u];
        let mut next = (f64::INFINITY, 0, 0);
        for (v, &(a, b)) in points.iter().enumerate() {
            if used[v] {
                continue;
            }
            let edge = ((a - x).abs() + (b - y).abs(), u);
            if edge < best[v] {
                best[v] = edge
            }
            let key = (best[v].0, best[v].1, v);
            if key < next {
                next = key
            }
        }
        out.push((next.1, next.2));
        u = next.2;
    }
    out
}
#[pymodule]
fn _geometry(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Scene>()?;
    m.add_function(wrap_pyfunction!(score, m)?)?;
    m.add_function(wrap_pyfunction!(shifts, m)?)?;
    m.add_function(wrap_pyfunction!(mst, m)?)?;
    m.add_function(wrap_pyfunction!(box_pairs, m)?)?;
    Ok(())
}
