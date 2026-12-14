from io import BytesIO
from unittest import TestCase
from unittest.mock import patch, call

from PIL import Image as PILImage
from pypdf import PdfReader

from app.models import Artwork, Artist, Image
from app.services.pdf import render_artwork_pdf


class ArtworkPdfTest(TestCase):
    def setUp(self):
        self.work = Artwork(
            inventory_number=42, title="Картина", artist=Artist(name_ru="Анна"),
            coauthors=[Artist(name_ru="Иван")], techniques=[], tags=[],
            images=[
                Image(id=1, url="/images/hidden", is_internal=True, is_primary=True, sort_order=0),
                Image(id=2, url="/images/last", is_primary=False, sort_order=4),
                Image(id=3, url="/images/cover", is_primary=True, sort_order=5),
                Image(id=4, url="/images/broken", is_primary=False, sort_order=1),
                Image(id=5, url="/images/detail", is_primary=False, sort_order=2),
            ],
        )

    @patch("app.services.pdf.get_image_bytes")
    def test_all_public_images(self, fetch):
        def photo(key):
            if key == "broken":
                raise OSError("unavailable")
            buf = BytesIO()
            size = {"cover": (900, 300), "detail": (300, 900), "last": (500, 500)}[key]
            PILImage.new("RGB", size, "red").save(buf, format="JPEG")
            return buf.getvalue(), "image/jpeg"

        fetch.side_effect = photo
        pdf = PdfReader(BytesIO(render_artwork_pdf(self.work)))
        self.assertEqual(fetch.call_args_list, [call(k) for k in ("cover", "broken", "detail", "last")])
        self.assertEqual(len(pdf.pages), 3)
        self.assertIn("Анна, Иван", pdf.pages[0].extract_text())
        # Ресурсы общие для всех страниц. Проверяем фактические команды отрисовки.
        sizes = []
        for page in pdf.pages:
            objects = page["/Resources"]["/XObject"]
            drawn = [objects[args[0]] for args, op in page.get_contents().operations if op == b"Do"]
            self.assertEqual(len(drawn), 1)
            sizes.append((drawn[0]["/Width"], drawn[0]["/Height"]))
        self.assertEqual(sizes, [(900, 300), (300, 900), (500, 500)])

    @patch("app.services.pdf.get_image_bytes")
    def test_all_internal(self, fetch):
        for img in self.work.images:
            img.is_internal = True
        pdf = PdfReader(BytesIO(render_artwork_pdf(self.work)))
        fetch.assert_not_called()
        self.assertEqual(len(pdf.pages[0].images), 0)
