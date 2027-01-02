"""
Script that draws a triangle in 3D space with arbitrary vertex coordinates
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple

import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

# Relative tolerance for collinearity: the points count as collinear when the
# triangle's area is below this fraction of |AB|·|AC| (i.e. the angle at A is
# below ~1e-9 rad), so the check works the same at every coordinate scale.
COLLINEARITY_TOLERANCE = 1e-9

DEFAULT_OUTPUT = Path(__file__).resolve().parent / 'triangle_3d.png'


@dataclass(frozen=True)
class Triangle:
    """A validated triangle and its measurements."""
    A: np.ndarray
    B: np.ndarray
    C: np.ndarray
    ab: float
    ac: float
    bc: float
    area: float


def make_triangle(A: Sequence[float], B: Sequence[float], C: Sequence[float]) -> Triangle:
    """
    Validates three vertices and computes side lengths and area.

    Raises:
        ValueError: If two vertices coincide or the points are collinear
    """
    A, B, C = (np.asarray(p, dtype=float) for p in (A, B, C))
    for p in (A, B, C):
        if p.shape != (3,) or not np.all(np.isfinite(p)):
            raise ValueError("Each vertex needs three finite coordinates [x, y, z].")

    if np.array_equal(A, B) or np.array_equal(A, C) or np.array_equal(B, C):
        raise ValueError("Two or more vertices have identical coordinates. This is not a triangle.")

    AB = B - A
    AC = C - A
    ab, ac = float(np.linalg.norm(AB)), float(np.linalg.norm(AC))
    cross_norm = float(np.linalg.norm(np.cross(AB, AC)))
    # |AB × AC| = |AB|·|AC|·sin(angle), so this compares the sine of the angle at A.
    if cross_norm <= COLLINEARITY_TOLERANCE * ab * ac:
        raise ValueError("The points are collinear. This is not a triangle.")

    return Triangle(A, B, C, ab, ac, float(np.linalg.norm(C - B)), 0.5 * cross_norm)


def calculate_axis_ranges(points: np.ndarray, margin_factor: float = 0.1) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
    """
    Calculates axis ranges for the 3D plot, always including the point (0,0,0)

    Args:
        points: array of points to take into account
        margin_factor: margin factor (default 0.1 = 10%)

    Returns:
        tuple containing (x_range, y_range, z_range)
    """
    min_xyz = np.min(points, axis=0)
    max_xyz = np.max(points, axis=0)

    # Always include zero on each axis
    min_x, min_y, min_z = np.minimum([0, 0, 0], min_xyz)
    max_x, max_y, max_z = np.maximum([0, 0, 0], max_xyz)

    # Add margin
    margin_x = (max_x - min_x) * margin_factor if max_x != min_x else 1
    margin_y = (max_y - min_y) * margin_factor if max_y != min_y else 1
    margin_z = (max_z - min_z) * margin_factor if max_z != min_z else 1

    return (
        (min_x - margin_x, max_x + margin_x),
        (min_y - margin_y, max_y + margin_y),
        (min_z - margin_z, max_z + margin_z)
    )


def print_measurements(triangle: Triangle) -> None:
    A, B, C = triangle.A, triangle.B, triangle.C
    print("\nVertex coordinates:")
    print(f"A = ({A[0]:.2f}, {A[1]:.2f}, {A[2]:.2f})")
    print(f"B = ({B[0]:.2f}, {B[1]:.2f}, {B[2]:.2f})")
    print(f"C = ({C[0]:.2f}, {C[1]:.2f}, {C[2]:.2f})")

    print("\nTriangle side lengths:")
    print(f"AB = {triangle.ab:.2f}")
    print(f"AC = {triangle.ac:.2f}")
    print(f"BC = {triangle.bc:.2f}")

    print(f"\nTriangle area: {triangle.area:.2f}")


def plot_triangle(triangle: Triangle, output_path: Path = DEFAULT_OUTPUT, show: bool = True) -> Path:
    """Draws the triangle, saves the figure to ``output_path`` and optionally shows it."""
    A, B, C = triangle.A, triangle.B, triangle.C
    fig = plt.figure(figsize=(10, 8))
    ax = fig.add_subplot(111, projection='3d')

    # Draw the triangle's edges
    vertices = np.array([A, B, C, A])
    ax.plot(vertices[:, 0], vertices[:, 1], vertices[:, 2],
            'b-', linewidth=2, label='Edges')

    # Fill the triangle
    poly = Poly3DCollection([[A, B, C]], alpha=0.3, facecolor='cyan',
                            edgecolor='blue', linewidth=2)
    ax.add_collection3d(poly)

    # Draw the vertices
    vertices_array = np.array([A, B, C])
    ax.scatter(vertices_array[:, 0], vertices_array[:, 1],
               vertices_array[:, 2], c='red', s=100, marker='o')

    # Label the vertices
    for name, p in (("A", A), ("B", B), ("C", C)):
        ax.text(p[0], p[1], p[2], f'  {name}({p[0]:.1f},{p[1]:.1f},{p[2]:.1f})',
                fontsize=12, color='red')

    # Label the side lengths
    for (p, q), length in (((A, B), triangle.ab), ((A, C), triangle.ac), ((B, C), triangle.bc)):
        mid = (p + q) / 2
        ax.text(mid[0], mid[1], mid[2], f'  {length:.1f}', fontsize=10, color='green')

    # Plot settings
    ax.set_xlabel('X', fontsize=12)
    ax.set_ylabel('Y', fontsize=12)
    ax.set_zlabel('Z', fontsize=12)
    ax.set_title('Triangle in 3D Space', fontsize=14, fontweight='bold')

    # Set axis ranges
    all_points = np.array([A, B, C, [0, 0, 0]])
    x_range, y_range, z_range = calculate_axis_ranges(all_points)
    ax.set_xlim(x_range)
    ax.set_ylim(y_range)
    ax.set_zlim(z_range)
    # Equal scale on all axes, so angles and side lengths are not distorted.
    ax.set_box_aspect([high - low for low, high in (x_range, y_range, z_range)])

    ax.grid(True, alpha=0.3)
    ax.legend()
    plt.tight_layout()

    plt.savefig(output_path)
    print(f"\nPlot saved as {output_path}")
    if show:
        plt.show()
    plt.close(fig)
    return output_path


def draw_triangle_3d(A: List[float], B: List[float], C: List[float]) -> bool:
    """
    Draws a triangle in 3D space after checking that the points form a
    triangle (not collinear and not identical).

    Returns:
        True if the triangle was drawn, False if the points are invalid

    Example:
        >>> draw_triangle_3d([0, 0, 0], [1, 0, 0], [0, 1, 0])
    """
    try:
        triangle = make_triangle(A, B, C)
    except ValueError as e:
        print(f"Error: {e}")
        return False
    print_measurements(triangle)
    plot_triangle(triangle)
    return True


def get_vertex_coordinates(vertex_name: str) -> List[float]:
    """
    Prompts the user for a vertex's coordinates

    Args:
        vertex_name: vertex name (e.g. 'A', 'B', 'C')

    Returns:
        list [x, y, z] with the coordinates
    """
    while True:
        print(f"\nEnter the coordinates for vertex {vertex_name}:")
        try:
            coordinates = [float(input(f"  {axis}{vertex_name}: ")) for axis in "XYZ"]
        except ValueError:
            print("Error! Enter numbers (e.g. 1.5, 2, -3.14)")
            continue
        if not all(np.isfinite(coordinates)):
            print("Error! Coordinates must be finite numbers.")
            continue
        return coordinates


def main() -> int:
    print("=" * 60)
    print("Drawing a triangle in 3D space")
    print("=" * 60)
    print("\nThe program will draw a triangle based on the given coordinates")
    print("of three vertices in 3D space (X, Y, Z).")

    try:
        vertex_a = get_vertex_coordinates('A')
        vertex_b = get_vertex_coordinates('B')
        vertex_c = get_vertex_coordinates('C')
    except (KeyboardInterrupt, EOFError):
        print("\n\nProgram interrupted.")
        return 0

    return 0 if draw_triangle_3d(vertex_a, vertex_b, vertex_c) else 1


if __name__ == "__main__":
    sys.exit(main())
