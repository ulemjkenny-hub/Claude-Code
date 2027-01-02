"""Two looks on one engine. 'vox' is the default; 'ez' is the EZ Эдийн Засаг house style."""

VOX = dict(
    name="vox", ground="newsprint", sheet="white", table="grid", ink="#050505", ink2="#2c2a28",
    head="serif-bi", body="serif", bodyb="serif-b", label="sans-b", title="cond", num="serif-bi", mapcap="cond", mapit="serif-i",
    hl="yellow", pen="red", pen2="blue", chip="#efece4", shadow="soft", source="Source: ",
    transitions=("cut", "speed", "clouds", "paper", "burn", "fade"), banned=(), sound=True,
)
EZ = dict(
    name="ez", ground="night", sheet="ez", table="night", ink="#161616", ink2="#5b544a",
    head="sans-blk", body="sans-sb", bodyb="sans-b", label="sans-blk", title="ez-blk", num="sans-blk", mapcap="ez-blk", mapit="ez-m",
    hl="#f0a893", pen="#e8573a", pen2="#e8573a", chip="#f1ebdd", shadow="dots", source="Эх сурвалж: ",
    transitions=("cut", "clouds", "fade"), banned=("screen",), sound=False,  # EZ animations are always silent; the EZ list bans fake UI, RGB split, whip pan, zoom blur
)
PAIRED = ("speed", "clouds", "paper", "burn")  # transitions with two halves: one ends the first clip, the other opens the next
THEMES = {"vox": VOX, "ez": EZ}
