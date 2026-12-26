import json
from datetime import date
from pathlib import Path
import tempfile
import unittest
from PIL import Image
from banner_qa import run, main, contrast_ratio, price_check
from make_demo import create_demo


class BannerChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.manifest = create_demo(self.root)
        self.today = date(2026, 12, 26)

    def tearDown(self):
        self.tmp.cleanup()

    def modify(self, callback):
        data=json.loads(self.manifest.read_text())
        callback(data)
        self.manifest.write_text(json.dumps(data))

    def result(self):
        return run(self.manifest, self.today)

    def test_demo_passes(self):
        self.assertTrue(self.result()["passed"])

    def test_single_product_pixel_detected(self):
        path=self.root/"banner.png"
        with Image.open(path) as im:
            image=im.copy()
        image.putpixel((200,350),(255,0,0))
        image.save(path)
        result=self.result()
        self.assertFalse(result["passed"])
        self.assertEqual(result["checks"][1]["changed_pixels"],1)

    def test_background_does_not_affect_identity(self):
        path=self.root/"banner.png"
        with Image.open(path) as im:
            image=im.copy()
        image.putpixel((10,10),(255,0,0))
        image.save(path)
        self.assertTrue(self.result()["passed"])

    def test_wrong_size_fails(self):
        self.modify(lambda d:d.update(size=[1080,1080]))
        self.assertFalse(self.result()["passed"])

    def test_discount_math_fails(self):
        self.modify(lambda d:d["prices"].update(discount_percent=41))
        self.assertFalse(self.result()["passed"])

    def test_expired_fails(self):
        self.modify(lambda d:d["prices"].update(valid_until="2026-12-25"))
        self.assertFalse(self.result()["passed"])

    def test_same_day_valid(self):
        self.modify(lambda d:d["prices"].update(valid_until="2026-12-26"))
        self.assertTrue(self.result()["passed"])

    def test_bad_contrast_fails(self):
        self.modify(lambda d:d["text_regions"][0].update(foreground="#173748"))
        self.assertFalse(self.result()["passed"])

    def test_small_glyph_fails(self):
        self.modify(lambda d:d["text_regions"][0].update(glyph_height_px=9))
        self.assertFalse(self.result()["passed"])

    def test_outside_rect_rejected(self):
        self.modify(lambda d:d["product"].update(rect=[0,0,601,600]))
        with self.assertRaises(ValueError):
            self.result()

    def test_empty_alpha_rejected(self):
        Image.new("RGBA",(120,200)).save(self.root/"product.png")
        with self.assertRaises(ValueError):
            self.result()

    def test_exact_contrast(self):
        self.assertAlmostEqual(contrast_ratio((0,0,0),(255,255,255)),21.0)

    def test_half_up(self):
        self.assertTrue(price_check({"old":"200","new":"199","discount_percent":1},self.today)[0]["pass"])

    def test_invalid_prices(self):
        with self.assertRaises(ValueError):
            price_check({"old":"0","new":"0","discount_percent":0},self.today)

    def test_exit_codes(self):
        self.assertEqual(main([str(self.manifest),"--as-of","2026-12-26"]),0)
        self.modify(lambda d:d["prices"].update(discount_percent=14))
        self.assertEqual(main([str(self.manifest),"--as-of","2026-12-26"]),1)
        self.assertEqual(main([str(self.root/"not-there.json")]),2)


if __name__=="__main__":
    unittest.main()
