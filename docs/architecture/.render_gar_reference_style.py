from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon


OUT = Path("docs/architecture/GAR-presentation-architecture.png")
W, H = 1680, 2320
BLACK = "#111111"
ICON = "#292929"
ARROW = "#6A6A6A"
BORDER = "#D2D2D2"
CARD = "#FCFCFC"
SOFT = "#F8F8F8"
WHITE = "#FFFFFF"
FONT = "Arial"

fig = plt.figure(figsize=(16.8, 23.2), dpi=160, facecolor=WHITE)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(H, 0)
ax.axis("off")


def line(points, color=ARROW, lw=2.0, head=False, dashed=False, z=1, scale=15):
    style = (0, (5, 4)) if dashed else "solid"
    for a, b in zip(points[:-1], points[1:]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=lw,
                linestyle=style, solid_capstyle="round", zorder=z)
    if head and len(points) > 1:
        ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>",
            mutation_scale=scale, linewidth=lw, color=color, linestyle=style,
            shrinkA=0, shrinkB=0, zorder=z + .1))


def icon(kind, x, y, scale=1.0):
    c, lw = ICON, 2.5 * scale
    def circ(cx, cy, r, fill=False):
        ax.add_patch(Circle((cx, cy), r*scale, fill=fill,
            edgecolor=c, facecolor=(c if fill else "none"), linewidth=lw, zorder=5))
    def path(xs, ys):
        ax.plot(xs, ys, color=c, lw=lw, solid_capstyle="round", solid_joinstyle="round", zorder=5)
    if kind == "screen":
        ax.add_patch(FancyBboxPatch((x-25*scale,y-18*scale),50*scale,36*scale,
            boxstyle=f"round,pad=0,rounding_size={4*scale}",fill=False,edgecolor=c,linewidth=lw,zorder=5))
        path([x-25*scale,x+25*scale],[y-7*scale,y-7*scale])
        path([x,x],[y+18*scale,y+25*scale]); path([x-13*scale,x+13*scale],[y+25*scale,y+25*scale])
    elif kind == "server":
        for yy in (y-17*scale,y+2*scale):
            ax.add_patch(FancyBboxPatch((x-25*scale,yy),50*scale,14*scale,
                boxstyle=f"round,pad=0,rounding_size={2*scale}",fill=False,edgecolor=c,linewidth=lw,zorder=5))
            circ(x-16*scale,yy+7*scale,1.7*scale,True)
    elif kind == "registry":
        pts=[(x-17*scale,y-12*scale),(x+17*scale,y-12*scale),(x,y+18*scale)]
        for px,py in pts: circ(px,py,5.2*scale)
        path([x-12*scale,x,x+12*scale],[y-11*scale,y+12*scale,y-11*scale])
    elif kind == "gear":
        circ(x,y,13*scale); circ(x,y,5*scale)
        for dx,dy in ((0,-23),(0,23),(-23,0),(23,0),(-16,-16),(16,-16),(-16,16),(16,16)):
            path([x+dx*.68*scale,x+dx*scale],[y+dy*.68*scale,y+dy*scale])
    elif kind == "robot":
        ax.add_patch(FancyBboxPatch((x-22*scale,y-18*scale),44*scale,39*scale,
            boxstyle=f"round,pad=0,rounding_size={9*scale}",fill=False,edgecolor=c,linewidth=lw,zorder=5))
        path([x,x],[y-28*scale,y-18*scale]); circ(x,y-30*scale,2.2*scale,True)
        circ(x-9*scale,y-3*scale,2.2*scale,True); circ(x+9*scale,y-3*scale,2.2*scale,True)
        path([x-8*scale,x+8*scale],[y+10*scale,y+10*scale])
    elif kind == "shield":
        ax.add_patch(Polygon([(x,y-28*scale),(x+23*scale,y-17*scale),(x+19*scale,y+9*scale),
            (x,y+29*scale),(x-19*scale,y+9*scale),(x-23*scale,y-17*scale)],closed=True,
            fill=False,edgecolor=c,linewidth=lw,zorder=5))
        path([x-11*scale,x-3*scale,x+13*scale],[y+1*scale,y+10*scale,y-9*scale])
    elif kind == "person":
        circ(x,y-13*scale,10*scale)
        path([x-24*scale,x-17*scale,x+17*scale,x+24*scale],
             [y+28*scale,y+8*scale,y+8*scale,y+28*scale])
    elif kind == "warning":
        ax.add_patch(Polygon([(x,y-28*scale),(x+27*scale,y+22*scale),(x-27*scale,y+22*scale)],closed=True,
            fill=False,edgecolor=c,linewidth=lw,zorder=5))
        path([x,x],[y-10*scale,y+5*scale]); circ(x,y+13*scale,1.8*scale,True)
    elif kind == "db":
        ax.add_patch(Ellipse((x,y-18*scale),48*scale,15*scale,fill=False,edgecolor=c,linewidth=lw,zorder=5))
        path([x-24*scale,x-24*scale],[y-18*scale,y+17*scale]); path([x+24*scale,x+24*scale],[y-18*scale,y+17*scale])
        ax.add_patch(Arc((x,y),48*scale,15*scale,theta1=180,theta2=360,color=c,linewidth=lw,zorder=5))
        ax.add_patch(Ellipse((x,y+17*scale),48*scale,15*scale,fill=False,edgecolor=c,linewidth=lw,zorder=5))
    elif kind == "chart":
        path([x-24*scale,x-24*scale,x+25*scale],[y+22*scale,y-22*scale,y-22*scale])
        path([x-17*scale,x-5*scale,x+5*scale,x+20*scale],[y+11*scale,y-2*scale,y+5*scale,y-14*scale])
    elif kind == "document":
        ax.add_patch(Polygon([(x-20*scale,y-27*scale),(x+10*scale,y-27*scale),(x+22*scale,y-15*scale),
            (x+22*scale,y+27*scale),(x-20*scale,y+27*scale)],closed=True,fill=False,edgecolor=c,linewidth=lw,zorder=5))
        path([x+10*scale,x+10*scale,x+22*scale],[y-27*scale,y-15*scale,y-15*scale])
        for yy in (-4,6,16): path([x-11*scale,x+12*scale],[y+yy*scale,y+yy*scale])


def card(x, y, w, h, title, subtitle, symbol, fill=CARD,
         title_size=31, body_size=20, title_color=BLACK):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0,rounding_size=22",
        facecolor=fill,edgecolor=BORDER,linewidth=1.45,zorder=3))
    icon(symbol,x+92,y+h/2,1.12)
    tx=x+205
    ax.text(tx,y+h*.43,title,ha="left",va="center",fontsize=title_size,fontweight="bold",
        color=title_color,family=FONT,zorder=5)
    ax.text(tx,y+h*.72,subtitle,ha="left",va="center",fontsize=body_size,
        color=BLACK,family=FONT,zorder=5)


def small_step(x,y,w,h,n,title,subtitle,symbol):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0,rounding_size=14",
        facecolor=WHITE,edgecolor=BORDER,linewidth=1.2,zorder=3))
    icon(symbol,x+44,y+h/2,.66)
    ax.text(x+90,y+h*.39,f"{n}  {title}",ha="left",va="center",fontsize=18,
        fontweight="bold",color=BLACK,family=FONT,zorder=5)
    ax.text(x+90,y+h*.72,subtitle,ha="left",va="center",fontsize=13.5,
        color=BLACK,family=FONT,zorder=5)


def outcome(x,y,w,h,title,subtitle,symbol):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0,rounding_size=22",
        facecolor=SOFT,edgecolor=BORDER,linewidth=1.45,zorder=3))
    icon(symbol,x+58,y+h/2,.92)
    ax.text(x+108,y+h*.42,title,ha="left",va="center",fontsize=23,fontweight="bold",
        color=BLACK,family=FONT,zorder=5)
    ax.text(x+108,y+h*.72,subtitle,ha="left",va="center",fontsize=14.2,
        color=BLACK,family=FONT,zorder=5)


def support(x,y,w,h,title,subtitle,symbol):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0,rounding_size=18",
        facecolor=SOFT,edgecolor=BORDER,linewidth=1.3,zorder=3))
    icon(symbol,x+50,y+h/2,.78)
    ax.text(x+92,y+h*.40,title,ha="left",va="center",fontsize=18.5,fontweight="bold",
        color=BLACK,family=FONT,zorder=5)
    ax.text(x+92,y+h*.71,subtitle,ha="left",va="center",fontsize=12.5,
        color=BLACK,family=FONT,zorder=5)


def arrow_down(cx, y1, y2):
    line([(cx,y1),(cx,y2)],head=True,lw=2.0,scale=16)


# Typography and calm white space follow the supplied reference.
ax.text(86,105,"GAR architecture",ha="left",va="center",fontsize=45,
        fontweight="bold",color=BLACK,family=FONT,zorder=5)
ax.text(88,177,"Resilient and Governed AI Agent Platform",ha="left",va="center",
        fontsize=26,color=BLACK,family=FONT,zorder=5)

# Main request and runtime path.
card(85,230,1510,140,"GAR command center","React + TypeScript  •  requester, approver, operator","screen")
arrow_down(840,370,412)
card(85,420,1510,140,"FastAPI request boundary","Typed requests  •  server-derived demo identity","server")
arrow_down(840,560,602)
card(85,610,1510,140,"Agent profile registry","Authorize active profile  •  pin immutable version","registry")
arrow_down(840,750,792)
card(85,800,1510,140,"Bounded run orchestrator","Explicit run state machine  •  turn and proposal budgets","gear")

# Model reasoning is isolated from the trusted runtime.
line([(840,940),(840,970),(440,970),(440,1000)],head=True)
card(85,1000,710,150,"Model adapter","Scripted default  •  provider-isolated","robot",title_size=27,body_size=18)
card(885,1000,710,150,"Model providers","Optional Ollama / Gemini  •  untrusted output","warning",title_size=27,body_size=18)
line([(795,1045),(885,1045)],head=True,lw=1.9)
line([(885,1100),(795,1100)],head=True,lw=1.9)

# PEP is a visible, ordered gate; OPA remains a separate policy service.
line([(440,1150),(440,1170),(635,1170),(635,1230)],head=True)
ax.add_patch(FancyBboxPatch((85,1180),1110,300,boxstyle="round,pad=0,rounding_size=20",
    facecolor=SOFT,edgecolor=BORDER,linewidth=1.5,zorder=2))
ax.text(122,1208,"POLICY ENFORCEMENT POINT",ha="left",va="center",fontsize=13.5,
        fontweight="bold",color=BLACK,family=FONT,zorder=5)
small_step(120,1230,1040,68,"1","Validate action","Strict schema • canonicalize • invalid proposal stops","document")
small_step(120,1315,1040,68,"2","Check registered capability","AGENT_REGISTRY mismatch → audited DENY; skip OPA","registry")
small_step(120,1400,1040,68,"3","Evaluate policy","OPA / Rego • undefined or failed result → stop","shield")
line([(635,1298),(635,1315)],head=True,lw=1.8,scale=12)
line([(635,1383),(635,1400)],head=True,lw=1.8,scale=12)
card(1245,1265,350,180,"OPA / Rego PDP","Separate local policy service","shield",fill=SOFT,title_size=23,body_size=16)
ax.text(1420,1422,"ALLOW • DENY • REQUIRE_APPROVAL",ha="center",va="center",fontsize=10.8,
        color=BLACK,family=FONT,zorder=5)
line([(1160,1434),(1245,1434)],head=True,lw=1.8,scale=13)
line([(1245,1458),(1160,1458)],head=True,lw=1.8,scale=13)

# Outcomes and the exact-action approval route.
line([(635,1480),(635,1510),(840,1510),(840,1530)],head=True)
ax.add_patch(Polygon([(840,1530),(990,1600),(840,1670),(690,1600)],closed=True,
    facecolor=WHITE,edgecolor=ICON,linewidth=2.1,zorder=3))
ax.text(840,1600,"Policy\noutcome?",ha="center",va="center",fontsize=22,
        fontweight="bold",color=BLACK,family=FONT,zorder=5)
line([(690,1600),(305,1600),(305,1690)],head=True)
line([(840,1670),(840,1690)],head=True)
line([(990,1600),(1375,1600),(1375,1690)],head=True)
ax.text(483,1572,"DENY / ERROR",ha="center",va="center",fontsize=15,fontweight="bold",color=BLACK,family=FONT,zorder=5)
ax.text(840,1680,"REQUIRE_APPROVAL",ha="center",va="center",fontsize=13.5,fontweight="bold",color=BLACK,family=FONT,zorder=5)
ax.text(1184,1572,"ALLOW",ha="center",va="center",fontsize=15,fontweight="bold",color=BLACK,family=FONT,zorder=5)
outcome(85,1690,440,150,"Stop + audit","No protected tool dispatch","warning")
outcome(620,1690,440,150,"Human approval","Exact action • expiry • revalidate","person")
outcome(1155,1690,440,150,"ALLOW","Current policy decision","shield")

# Approval and ALLOW converge only at the authorized executor.
line([(840,1840),(840,1874),(315,1874),(315,1900)],head=True)
line([(1375,1840),(1375,1858),(315,1858),(315,1874)],head=False)
ax.text(790,1860,"approved + re-allowed",ha="center",va="center",fontsize=11.5,
        fontweight="bold",color=BLACK,family=FONT,bbox=dict(facecolor=WHITE,edgecolor="none",pad=2),zorder=6)
outcome(85,1900,460,140,"Authorized executor","Allowlisted • idempotent • reconcile","shield")
outcome(610,1900,460,140,"Synthetic expense adapter","Local demo action","server")
outcome(1135,1900,460,140,"Synthetic expense state","No real side effects","db")
line([(545,1970),(610,1970)],head=True)
line([(1070,1970),(1135,1970)],head=True)

# Shared evidence, evaluation and command-center services.
line([(305,1840),(54,1840),(54,2080),(270,2080)],head=False,lw=1.7)
for cx in (315,840,1365): line([(cx,2040),(cx,2080)],head=False,lw=1.7)
line([(270,2080),(1410,2080)],head=False,lw=1.7)
for cx in (262,647,1032,1417): line([(cx,2080),(cx,2130)],head=True,lw=1.8,scale=14)
support(85,2130,355,155,"PostgreSQL","Runs • profiles • approvals • actions","db")
support(470,2130,355,155,"Telemetry","Redacted traces • audit outcomes","chart")
support(855,2130,355,155,"Evaluation","Offline scenarios • sampled online","shield")
support(1240,2130,355,155,"Operations","Inventory • incidents • recovery • cost","gear")

fig.savefig(OUT,dpi=160,facecolor=WHITE)
plt.close(fig)
print(f"Wrote {OUT.resolve()} ({W*160//100}x{H*160//100})")
