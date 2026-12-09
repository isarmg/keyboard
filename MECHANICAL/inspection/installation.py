"""Bounds for an underside assembly fixture with three interpolated machine axes."""
from dataclasses import dataclass
from math import atan2, cos, hypot, radians, sin

import cadquery as cq
from shapely.geometry import MultiPoint, Polygon, box as rectangle

import hardware_design as design
from MECHANICAL.model.components import box

# Rotation about a fixed case X-axis, followed by translation in case coordinates.
PIVOT = (design.USB.x, (design.USB.inner_y + design.USB.outer_y) / 2, design.USB.center_z)
# Each station is specified by axial setback and receptacle-end-up pitch.
STATIONS = ((4.10, 3.35), (3.10, 3.35), (1.70, 2.60), (.70, 1.90), (.25, 1.50), (0., 0.))
LIFT = 10.
ANGLE_ERROR = .035
BOARD_REGISTRATION = (.02, .035, .035)
BOARD_THICKNESS_TOLERANCE = .05
SHELL_REGISTRATION = (.04, .10, .04)
# Before final contact the fixture registers on front copper. Pitch and XY then
# lock and the board rises to the mating upper faces with a force-limited stop.
LEVEL_APPROACH = .050


@dataclass(frozen=True)
class Pose:
    angle: float
    y: float
    z: float

    def apply(self, shape):
        x, y, z = PIVOT
        return shape.rotate(PIVOT, (x+1, y, z), self.angle).translate((0, self.y, self.z))

    def yz(self, y, z):
        _, py, pz = PIVOT
        c, s = cos(radians(self.angle)), sin(radians(self.angle))
        return py+(y-py)*c-(z-pz)*s+self.y, pz+(y-py)*s+(z-pz)*c+self.z

    def midpoint(self, other):
        return Pose((self.angle+other.angle)/2, (self.y+other.y)/2, (self.z+other.z)/2)


def fixture_poses(stations=STATIONS):
    _, py, _ = PIVOT
    poses = []
    for setback, angle in stations:
        # Center the tipped metal shell on the portion of the tunnel already engaged.
        center = (design.USB.inner_y + max(design.USB.inner_y, design.USB.shroud_y-setback))/2
        c, s = cos(radians(angle)), sin(radians(angle))
        poses.append(Pose(angle, (center-py)*(1-c)-setback*c, -(center-py+setback)*s))
    start = poses[0]
    approach = Pose(0., 0., -LEVEL_APPROACH)
    return [Pose(start.angle, start.y, start.z-LIFT), *poses[:-1], approach, poses[-1]]


def obround(width, height, radius, y0, y1, *, center_z=None):
    x, _, z = PIVOT
    z = z if center_z is None else center_z
    body = box(x-width/2, x+width/2, y0, y1, z-height/2, z+height/2)
    return cq.Workplane(obj=body).edges('|Y').fillet(radius).val()


def board_boxes(board):
    """Enclose the actual rounded perimeter. Internal cutouts can conservatively be filled."""
    b = board.BoundingBox()
    top = max((f for f in board.Faces() if abs(f.Center().z-b.zmax) < 2e-6
               and f.BoundingBox().zlen < 2e-6), key=lambda f: f.Area())
    points, _ = top.outerWire().sample(.002)
    outline = Polygon([(v.x, v.y) for v in points]).buffer(.004)
    xmin, ymin, xmax, ymax = outline.bounds
    # Tight bands near four outside corners; a broad box is sufficient between corners.
    cuts = [ymin+i*.30 for i in range(13)] + [ymax-i*.30 for i in reversed(range(13))]
    boxes = []
    for lo, hi in zip(cuts, cuts[1:]):
        region = outline.intersection(rectangle(xmin-1, lo, xmax+1, hi))
        x0, y0, x1, y1 = region.bounds
        boxes.append(box(x0, x1, y0, y1, b.zmin, b.zmax))
    return boxes


def swept_box(shape, first, last, *, connector=False, board=False):
    """Convex hull of endpoint boxes, enlarged for sagitta and fixture errors."""
    b = shape.BoundingBox()
    _, py, pz = PIVOT
    # Tails and shell move together, including any permitted fore-aft flush offset.
    local_x, local_y, local_z = SHELL_REGISTRATION if connector else (0., 0., 0.)
    # Thickness varies toward the back of a front-copper-referenced board.
    lower_z = BOARD_THICKNESS_TOLERANCE if board else local_z
    corners = [(y,z) for y in (b.ymin-local_y,b.ymax+local_y)
               for z in (b.zmin-lower_z,b.zmax+local_z)]
    points = [p.yz(y,z) for p in (first,last) for y,z in corners]
    dy = max(abs(y-py) for y,z in corners)
    dz = max(abs(z-pz) for y,z in corners)
    # Linear fixture translation cancels. Interpolation of the rotating point has
    # error <= max|second derivative|/8 over t in [0,1], also at the same t on the chord.
    sagitta = hypot(dy,dz)*radians(last.angle-first.angle)**2/8+.00002
    theta = radians(max(abs(first.angle),abs(last.angle))+ANGLE_ERROR)
    error = radians(ANGLE_ERROR)
    xm, ym, zm = (local_x, 0., 0.) if connector else BOARD_REGISTRATION
    translation_z_error = zm
    ym += sagitta + (dy*sin(theta)+dz)*error
    zm += sagitta + (dy+dz*sin(theta))*error
    hull = MultiPoint([(y+ey,z+ez) for y,z in points for ey in (-ym,ym)
                       for ez in (-zm,zm)]).convex_hull
    # A level stop on the fixture excludes negative actual pitch at the last
    # station. Bound the highest possible rotated corner independently of the
    # interpolation hull. In this quadrant Z increases with both local Y and Z.
    lo = max(0., radians(min(first.angle,last.angle))-error)
    high_y, high_z = b.ymax+local_y-py, b.zmax+local_z-pz
    extrema = [lo, theta]
    peak = atan2(high_y, high_z)
    if lo < peak < theta:
        extrema.append(peak)
    ceiling = (pz + max(high_y*sin(t)+high_z*cos(t) for t in extrema)
               + max(first.z,last.z) + translation_z_error + .00002)
    if board and first.angle == last.angle == 0 and first.y == last.y == 0:
        # Only the last motion is clamped. XY and pitch are locked first, then
        # the actual copper face is stopped by nine full supporting annuli.
        ceiling = min(ceiling, design.BOARD_TOP_Z)
    ymin, zmin, ymax, zmax = hull.bounds
    if ceiling < zmax:
        hull = hull.intersection(rectangle(ymin-1, zmin-1, ymax+1, ceiling))
    return (cq.Workplane('YZ', origin=(b.xmin-xm,0,0))
            .polyline(list(hull.exterior.coords)[:-1]).close().extrude(b.xlen+2*xm).val())


def shell_clearance(dimensions, housing, poses, *, angle_error=0., resolution=.002, center_z=None):
    """Enclose each segment's continuous translations and bound its continuous rotations."""
    w,h,r,y0,y1 = dimensions
    gauge = obround(*dimensions, center_z=center_z)
    _, py, _ = PIVOT
    radius = hypot(max(abs(y0-py),abs(y1-py)), h/2+abs((center_z or PIVOT[2])-PIVOT[2]))
    angular = 2*radius*sin(radians(angle_error)/2)
    gaps = [p.apply(gauge).distance(housing) for p in poses]
    observed = min(gaps)
    certified = []
    for first,last in zip(poses,poses[1:]):
        pending = [(first,last,0)]
        low, intervals = float('inf'), 0
        while pending:
            a,b,depth = pending.pop()
            mid = a.midpoint(b)
            c,s = cos(radians(mid.angle)),sin(radians(mid.angle))
            dy,dz = (b.y-a.y)/2,(b.z-a.z)/2
            # Enclose the full translation at fixed midpoint angle in its local frame.
            # Rectangular dilation in local Z keeps the same corner radius.
            axial, normal = abs(dy*c+dz*s), abs(-dy*s+dz*c)
            cover = obround(w,h+2*normal,r,y0-axial,y1+axial,center_z=center_z)
            rotation = 2*radius*sin(radians(abs(b.angle-a.angle))/4)
            bound = mid.apply(cover).distance(housing)-rotation-angular
            if bound >= observed-resolution-angular and bound>0:
                low = min(low,bound)
                intervals += 1
                continue
            exact = mid.apply(gauge).distance(housing)
            observed = min(observed,exact)
            if exact <= 1e-7 or depth >= 18:
                return {'status':'unresolved', 'midpoint_pitch_y_z':[mid.angle,mid.y,mid.z],
                        'midpoint_clearance_mm':round(exact,6),'conservative_bound_mm':round(bound,6)}
            pending.extend(((a,mid,depth+1),(mid,b,depth+1)))
        certified.append({'lower_bound_mm':round(low-5e-7,6),'intervals':intervals})
    return {'status':'pass','clearance_lower_bound_mm':min(c['lower_bound_mm'] for c in certified),
            'smallest_sampled_clearance_mm':round(observed,6),'phases':certified}
