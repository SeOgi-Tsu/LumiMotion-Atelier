"""Task definitions shared by the editor and CLI. No character coordinates."""

from collections import OrderedDict

# Full-figure maps preserve the illustration's alignment. The compiler uses the
# source pixels for all visible paint. AI paint is sampled under occlusions.
ALIGN = """Technical part extraction for 2D avatar rigging from the submitted illustration. Exact registration on the ORIGINAL canvas is the priority. Copy the drawing at the same size, location, proportions, rotation and perspective. Never center, enlarge, arrange, change the pose or crop the subject. Preserve the negative space and camera. """
PLATE = """Output just ONE isolated layer on genuine transparent RGBA, no background pixels, no grid, no checkers, no shadows outside this layer, no text. Keep the original brush work, palette, tapered lines, shading and small details. Reconstruct the missing paint where another layer occluded this one. """
MAP = """Produce a pixel-matched FLAT SEMANTIC SEGMENTATION MASK of the supplied drawing. Recolor every visible pixel in place. The result is a technical class map, with no black outlines, texture, gradient, lighting, shading, legend, reference, typography or original colors left. The silhouette, visible edges and all positions must not move. Color only what is visible, do not fill hidden parts. Use EXACTLY this solid palette:
- PURE BLUE #0000FF: back hair, rear locks, pigtails passing BEHIND shoulders or clothing, and the outer long hair at sides behind the face.
- PURE CYAN #00FFFF: foreground hair including bangs, flyaways, side locks IN FRONT OF the face and locks over the garment. Keep these distinct from the dark blue back hair.
- VIOLET #8000FF: only the ornaments on the head, hair ribbons, dangling charms, decorative pins, hats and headgear. Exclude any furry animal ears.
- PURE YELLOW #FFFF00: all visible face skin, nose, cheeks, chin, and human ears. Exclude neck.
- PURE GREEN #00FF00: BOTH complete visible eye shapes including whites, irises, eyeliner and lashes. Color each whole eye solid green. Do not connect the two.
- ORANGE #FF8000: only the eyebrow strokes.
- PURE RED #FF0000: only the mouth shape (lips and inside).
- WHITE #FFFFFF: neck, torso, clothing and rest of body, excluding arms.
- PURE MAGENTA #FF00FF: both arms, forearms and sleeves down to the wrist. Include their cuffs but not hands.
- BROWN #804000: each visible hand from the wrist through the fingertips. Keep individual fingers exact.
- ROSE PINK #FF8090: only actual furry animal ears above the head if present (fox or cat ears). Do not label human ears or hair pink.
- DARK FOREST GREEN #008040: only a visible animal tail, if present. Do not mistake long hair, clothing or ribbons for a tail. Do not add any missing category.
- BLACK #000000 or fully transparent: empty background outside the character and through holes between strands.
Preserve exact contours. Do not add color guides or any other objects. No gap between color regions."""
PROMPTS = OrderedDict(
    [
        ("map", ALIGN + MAP),
        (
            "body",
            ALIGN
            + PLATE
            + """Keep only the complete figure from immediately below the chin down, including the neck, clothing, sleeves, hands, ties, collar, accessories worn on the body, lower body and legs where present. Remove animal tails, the ENTIRE head and ALL hair, including long hair going behind the body or over shoulders and all hanging side locks. Restore a seamless natural neck going up a little way behind the jaw. Restore clean original clothing detail under all removed hair. Do not add a head or a wig. Do not extend the canvas.""",
        ),
        (
            "back",
            ALIGN
            + PLATE
            + """Keep ONLY the rear hair BEHIND the head and behind the body. Draw the smooth continuous rear mass of hair with its existing wisps, length, cut, inner color, ribbons of reflected light and empty spaces at outer tips. Complete the normally hidden area behind the face and the shoulders as natural darker inner hair. Like a single unbroken back-hair wig viewed from its INNER side. Remove the entire face, ears, skin, neck, clothing, arms and body. No animal ears, tail, bangs, front curls over clothing, foreground head ornament or face-shaped hole.""",
        ),
        (
            "face",
            ALIGN
            + PLATE
            + """Keep ONLY the bare featureless skin base of the character's face, including ears, jaw outline, nose shading and cheek blush. Restore the forehead and temples under bangs. Remove ALL eyes, lashes, eyebrows, irises, eye makeup and mouth, fill their places with natural unbroken facial skin. No hair, hairpins, neck, ears of a costume, clothing or body. Preserve original face outline and original position. A blank anime face for layering.""",
        ),
        (
            "fringe",
            ALIGN
            + PLATE
            + """Keep only the FOREGROUND HAIR: the bangs across the forehead, fine strands framing the cheeks, side locks and curls that hang OVER the clothing. Retain the crown, part, root and hairline in their original location. Restore the missing paint under any hair accessory. Remove any hair BEHIND the head and behind the body. No ornaments, bows, face, skin, ears, eyes, clothes, arms or body. Holes and negative spaces between the bangs must be transparent.""",
        ),
        (
            "eyes",
            ALIGN
            + PLATE
            + """Extract ONLY the two complete opened eyes with their beautiful original colors, full sclera, lash lines, highlights, irises and pupils in exact original position. Keep their true size and original distance. Complete the interrupted eyelid strokes if hidden by bangs. Do not include eyebrows, skin, nose, hair, mouth or background; the surrounding area must be fully transparent. Do not make a close-up.""",
        ),
        (
            "closed",
            ALIGN
            + PLATE
            + """Draw ONLY two elegant closed-eye lash lines fitted to the character's original two eyes for the fully closed stage of a natural relaxed blink. Match the original eyelid width and color, close them over the lower half of each original eye opening. Keep both outer and inner corners in place. No eyes open, sclera, irises, skin, eyebrows, cheeks, nose, mouth, hair or surrounding face. Leave generous empty transparent space, no close-up.""",
        ),
        (
            "mouth",
            ALIGN
            + PLATE
            + """Draw ONLY one gently open, oval, natural talking anime mouth centered precisely on the original lip line. Match the face's line color, perspective and style. It should be small in the frame, no wider than the source mouth, with a dark warm opening, a hint of upper teeth and a softly lighter tongue inside. No lips surrounding skin, face, eyes, nose or other parts. No close-up. Keep the original position and scale.""",
        ),
    ]
)
NAMES = {
    "map": "部件分区",
    "body": "颈部与衣料补全",
    "back": "后发遮挡补全",
    "face": "素面与额头补全",
    "fringe": "前发与侧发",
    "eyes": "眼睛与睫毛",
    "closed": "闭眼线",
    "mouth": "说话口型",
}
TIERS = {"base": ("map", "body", "back", "face"), "fine": tuple(PROMPTS)}
