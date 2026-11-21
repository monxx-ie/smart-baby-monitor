"""Build and run the PC preview of the LCD screens, then save them as PNG (needs gcc and pillow)."""
import subprocess, tempfile, os
from PIL import Image
here = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp()
exe = os.path.join(tmp, "preview")
subprocess.run(["gcc", "-O1", "-Wall", "-Wextra", f"-I{here}/stubs", f"-I{here}/../../firmware/include",
                os.path.join(here, "preview.c"), "-o", exe], check=True)
subprocess.run([exe], cwd=tmp, check=True)
names = ["lcd_ok", "lcd_warn", "lcd_alert", "lcd_alert2", "lcd_fault"]
sheet = Image.new("RGB", (240 * len(names) * 2 + 10 * len(names), 480), (0, 0, 0))
for i, n in enumerate(names):
    im = Image.open(os.path.join(tmp, n + ".ppm"))
    im.resize((480, 480), Image.NEAREST).save(os.path.join(here, n + ".png"))
    sheet.paste(im.resize((480, 480), Image.NEAREST), (i * 490, 0))
print("saved", names)
