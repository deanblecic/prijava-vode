import os
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from .models import Ocitanje
from .servisi import predaj_ocitanje
from .tests import Osnova, slika


def plava_slika():
    """Druga slika od one iz slika(): PDF iste slike ugrađuje samo jednom."""
    buf = BytesIO()
    Image.new("RGB", (20, 40), "blue").save(buf, "JPEG")
    return SimpleUploadedFile("vodomjer.jpg", buf.getvalue(), content_type="image/jpeg")


class IzvjestajPdfTest(Osnova):
    def setUp(self):
        super().setUp()
        self.administrator()
        self.mjesec = timezone.localdate().replace(day=1)
        self.o = predaj_ocitanje(self.ana, self.v3, "105", fotografija=slika())

    def preuzmi(self):
        self.client.login(username="dean", password="lozinka-123")
        return self.client.get(f"/izvjestaj/?mjesec={self.mjesec:%Y-%m}")

    def test_preuzima_pdf_s_fotografijom(self):
        r = self.preuzmi()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(
            r["Content-Disposition"], f'attachment; filename="izvjestaj-RI-ALB-2-{self.mjesec:%Y-%m}.pdf"'
        )
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(r.content.count(b"/Subtype /Image"), 1)

    def test_svaka_fotografija_u_izvjestaju(self):
        predaj_ocitanje(self.ivo, self.v4, "58", fotografija=plava_slika())
        self.assertEqual(self.preuzmi().content.count(b"/Subtype /Image"), 2)

    def test_bez_fotografije_ili_izgubljena_datoteka(self):
        Ocitanje.objects.filter(pk=self.o.pk).update(fotografija="")
        predaj_ocitanje(self.ivo, self.v4, "58", fotografija=slika())
        o4 = Ocitanje.objects.get(vodomjer=self.v4)
        os.remove(o4.fotografija.path)
        r = self.preuzmi()
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(b"/Subtype /Image", r.content)

    def test_mjesec_bez_ocitanja(self):
        self.client.login(username="dean", password="lozinka-123")
        r = self.client.get("/izvjestaj/?mjesec=2001-01")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_suvlasnik_ne_moze_preuzeti(self):
        self.client.login(username="ana", password="lozinka-123")
        self.assertEqual(self.client.get("/izvjestaj/").status_code, 403)

    def test_gumb_na_pregledu(self):
        self.client.login(username="dean", password="lozinka-123")
        self.assertContains(self.client.get(f"/?mjesec={self.mjesec:%Y-%m}"), f"/izvjestaj/?mjesec={self.mjesec:%Y-%m}")
