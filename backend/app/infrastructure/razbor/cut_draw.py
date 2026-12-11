"""Как рисовать каждую стрижку: длина по ориентиру, чёлка, пробор, объём, текстура.

Одного названия и короткой русской фразы нейронке мало: она оставляла причёску с фото,
и восемь образов выходили почти одинаковыми. Здесь каждая стрижка описана так, чтобы
силуэт отличался с первого взгляда.
"""

DRAW: dict[str, str] = {
    "pixie_classic": "A classic pixie cut: hair cropped very short at the sides and nape, ears "
    "fully visible, slightly longer soft piece-y hair on top swept forward, short wispy fringe "
    "above the brows. The neck is completely bare.",
    "pixie_long_top": "A long-top pixie: very short tapered sides and nape, ears visible, a "
    "longer voluminous top swept to one side into a long side fringe that brushes one brow.",
    "crop_textured": "A textured crop: short choppy piece-y layers all over, roughly 4 to 6 cm "
    "long, messy finger-styled texture, short broken fringe, ears partly visible, bare neck.",
    "bob_chin_blunt": "A blunt chin-length bob: all hair cut to one sharp straight line exactly "
    "at the chin, sleek and straight, centre or slight side parting, no layers, no fringe, the "
    "neck is visible below the hair.",
    "bob_french": "A French bob: short bob ending at the cheekbones to the jawline, straight "
    "short fringe cut just above the eyebrows, slightly tousled effortless texture.",
    "bob_asym": "An asymmetric bob: deep side parting, one side clearly longer reaching below "
    "the jaw, the other side shorter at the cheek, sleek straight finish.",
    "bob_graduated": "A graduated bob: stacked short back and nape, front pieces angled longer "
    "toward the chin, rounded volume at the crown, no fringe.",
    "lob_straight": "A straight lob: sleek blunt cut ending exactly between the chin and the "
    "shoulders, hair hangs straight and smooth, centre parting, no fringe, no hair on the "
    "shoulders.",
    "short_shag": "A short shag: many choppy layers, chin length, lots of texture and volume at "
    "the crown, wispy curtain fringe, messy undone look.",
    "curly_short": "Short curly cut: defined springy curls shaped into a rounded silhouette "
    "around the face, ends above the chin, volume at the sides and top.",
    "lob_wavy": "A wavy lob: hair ends just above the shoulders, loose beachy S-waves from the "
    "cheekbones down, side parting, airy tousled texture.",
    "shag_medium": "A medium shag: shoulder-skimming length with lots of choppy layers, "
    "curtain fringe split in the centre, volume at the crown, flicked-out piece-y ends.",
    "butterfly_cut": "A butterfly cut: short face-framing layers starting at the cheekbones, "
    "big bouncy blow-dried volume, ends at the collarbones curled outward.",
    "layered_medium": "Medium layered cut: soft layers ending at the shoulders, gentle movement, "
    "ends slightly flicked, side parting, no fringe.",
    "collarbone_blunt": "A collarbone blunt cut: thick straight hair cut to one heavy line at "
    "the collarbones, sleek and glossy, centre parting, only a hint of face-framing.",
    "curtain_medium": "Medium cut with curtain bangs: a fringe parted in the middle sweeping "
    "outward to the cheekbones, blending into soft shoulder-length layers.",
    "bardot_bangs_medium": "Bardot bangs: a long fluffy fringe covering the brows and parted "
    "slightly in the middle, voluminous shoulder-length layers, 60s bouncy blow-dry.",
    "curly_medium": "Medium curly cut: defined curls in a balanced rounded shape ending at the "
    "shoulders, volume at the roots and crown, no flat top.",
    "side_part_waves": "Deep side part with waves: a very deep side parting, glamorous soft "
    "Hollywood waves sweeping across the forehead, shoulder length.",
    "hush_cut": "A hush cut: wispy airy layers to the shoulders, soft curtain fringe, light "
    "feathery texture, ends broken and see-through.",
    "long_layers": "Long layered hair: ends well below the shoulders, long soft layers through "
    "the lengths, smooth blow-dry with gentle movement, side parting.",
    "long_blunt": "Long blunt hair: one sharp straight line well below the shoulders, poker "
    "straight and glossy, centre parting, no layers, no fringe.",
    "long_waves": "Long wavy hair: big glamorous loose curls from mid-length to the ends, ends "
    "below the shoulders, voluminous, side parting.",
    "curtain_long": "Long hair with curtain bangs: a centre-parted fringe sweeping to the "
    "cheekbones, long straight lengths below the shoulders.",
    "cascade": "A cascade cut: long hair below the shoulders with clearly stepped layers, the "
    "shortest layer at the chin framing the face, volume and bounce.",
    "face_framing_long": "Long hair with face-framing pieces: two or three long front strands "
    "cut from the chin to the collarbone, the rest long and one length, straight.",
    "curly_long": "Long curly hair: defined spiral curls well below the shoulders, big volume "
    "from the cheekbones down, natural curly texture.",
    "u_cut": "A long U-cut: long hair below the shoulders with ends in a soft rounded U shape at "
    "the back, smooth and sleek, centre parting.",
    "v_cut": "A long V-cut: long hair below the shoulders with ends tapering to a point in the "
    "middle of the back, layered sides, sleek finish.",
    "long_side_swept": "Long side-swept hair: a long fringe swept to one side across the "
    "forehead, blending into long layers below the shoulders.",
    "italian_bob": "An Italian bob: a full voluminous bob just below the chin, soft rounded ends "
    "curving slightly inward, bouncy blow-dry, side parting.",
    "birkin_bangs_long": "Birkin bangs: a light wispy see-through fringe reaching the eyebrows, "
    "long straight lengths below the shoulders, effortless 70s style.",
    "blowout_layers_90s": "90s blowout: long layers below the shoulders, huge round-brush volume "
    "at the roots, face-framing layers flipped outward, glossy supermodel blow-dry.",
    "bottleneck_bangs_medium": "Bottleneck bangs: a fringe short in the centre and longer at the "
    "temples like a bottle shape, shoulder-length layers.",
    "half_up": "Half-up hairstyle: the top section pulled back and secured at the crown, the "
    "rest left down and loose with soft waves.",
    "low_bun_face_frame": "A sleek low bun at the nape, hair pulled back smoothly, two thin "
    "strands left loose framing the face.",
    "curly_volume": "Natural curly volume: defined natural curls styled with cream, big round "
    "volume, no straightening.",
}

# Без этого нейронка оставляла причёску с фото и меняла только цвет.
RESTYLE = (
    "Completely restyle the hair: ignore the hairstyle in the photo and draw exactly the cut "
    "described, with its own length, fringe, parting, volume and texture. Do not keep the old "
    "parting, fringe or silhouette."
)


def draw_words(cut: dict[str, object]) -> str:
    """Описание стрижки для нейронки; у незнакомой стрижки остаётся текст из отчёта."""
    return DRAW.get(str(cut.get("id")), str(cut.get("description", "")))
