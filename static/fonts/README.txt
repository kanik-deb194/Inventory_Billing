FreeSans / FreeSansBold (GNU FreeFont), trimmed to Latin letters + the Taka sign (৳)
so PDFs can print money as ৳. License: GPLv3 with the font exception, which allows
embedding the font in documents such as the PDFs StockEase generates.
https://www.gnu.org/software/freefont/

StockTaka.ttf is made from FreeSans: it holds only the Taka sign (৳), enlarged so it is as
tall as the digits next to it. The website (static/src/input.css, @font-face "StockTaka")
and the PDFs use it, so the sign never looks tiny before an amount. Same license as FreeSans.
