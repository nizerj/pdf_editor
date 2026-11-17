"""PDF features - one module per feature, no GUI code.

Each module works on plain paths / PyMuPDF objects and returns plain Python
data, so it can be used and tested without pywebview. The GUI layer
(pdf_toolbox.gui.api) wires them to the JavaScript front-end.

    document     open a PDF, render pages, read existing form fields
    auto_detect  guess form fields from page drawings / underscores
    fillable     build an AcroForm (fillable) PDF from editor fields
    merge        concatenate PDFs
    fields       shared field dict model (not a feature by itself)
"""
