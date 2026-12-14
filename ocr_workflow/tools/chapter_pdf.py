"""Create image-only chapter PDFs with original JPEG streams and page geometry."""
import hashlib

from pypdf import PdfReader
from reportlab.pdfgen import canvas

POINTS_PER_PIXEL = 0.5  # 144 pixels per inch; embedded image pixels stay unchanged.


def title(data):
    year = data.get('publication_year')
    suffix = f' ({year})' if year else ''
    return f'{data["series"]}{suffix} #{data["chapter"]}'


def write_pdf(target, data, details, root):
    document = canvas.Canvas(str(target), pageCompression=1, invariant=1)
    document.setTitle(title(data))
    document.setSubject('来源 ' + '、'.join(data['source_issues']))
    document.setCreator('Comic translation workflow')
    for page, row in zip(data['pages'], details, strict=True):
        width, height = [value * POINTS_PER_PIXEL for value in row['dimensions']]
        document.setPageSize((width, height))
        if page['role'] == 'cover':
            key = f'cover-{row["order"]}'
            document.bookmarkPage(key)
            document.addOutlineEntry(page['issue'], key, level=0)
        # A JPEG filename is passed directly: ReportLab embeds its DCT stream.
        document.drawImage(str(root / row['output']), 0, 0, width=width, height=height)
        document.showPage()
    document.save()


def verify_pdf(target, data, details):
    document = PdfReader(str(target), strict=True)
    if document.is_encrypted or len(document.pages) != len(details):
        raise ValueError('PDF is encrypted or its page count differs from the selection')
    expected_title = title(data)
    if document.metadata.title != expected_title:
        raise ValueError('PDF title differs from the chapter/year')
    covers = [(index, page['issue']) for index, page in enumerate(data['pages'])
              if page['role'] == 'cover']
    outline = document.outline
    if len(outline) != len(covers):
        raise ValueError('PDF cover bookmarks are missing')
    for destination, (index, issue) in zip(outline, covers, strict=True):
        if (destination.title != issue or
                document.get_destination_page_number(destination) != index):
            raise ValueError('PDF cover bookmark differs from the selection')
    for page, row in zip(document.pages, details, strict=True):
        width, height = [value * POINTS_PER_PIXEL for value in row['dimensions']]
        box = page.mediabox
        if (abs(float(box.width) - width) > 0.001 or
                abs(float(box.height) - height) > 0.001 or page.rotation != 0):
            raise ValueError(f'PDF page geometry differs: {row["page_id"]}')
        images = list(page['/Resources']['/XObject'].values())
        if len(images) != 1:
            raise ValueError(f'Expected one complete image per page: {row["page_id"]}')
        image = images[0].get_object()
        if (image.get('/Subtype') != '/Image' or
                [int(image['/Width']), int(image['/Height'])] != row['dimensions']):
            raise ValueError(f'Embedded image dimensions differ: {row["page_id"]}')
        filters = image.get('/Filter', [])
        if not isinstance(filters, list):
            filters = [filters]
        if '/DCTDecode' not in filters:
            raise ValueError(f'Expected the original JPEG stream: {row["page_id"]}')
        if hashlib.sha256(image.get_data()).hexdigest() != row['output_sha256']:
            raise ValueError(f'Embedded JPEG bytes differ: {row["page_id"]}')
        # Inspect placement as well as image bytes: require one full-page draw.
        operations = page.get_contents().operations
        transforms = [args for args, op in operations if op == b'cm']
        draws = [args for args, op in operations if op == b'Do']
        identity = [1, 0, 0, 1, 0, 0]
        expected = [width, 0, 0, height, 0, 0]
        if (len(draws) != 1 or len(transforms) != 2 or
                any(abs(float(a)-b) > 0.001 for a,b in zip(transforms[0], identity)) or
                any(abs(float(a)-b) > 0.001 for a,b in zip(transforms[1], expected)) or
                any(op in (b'W', b'W*') for _,op in operations)):
            raise ValueError(f'Image is not drawn intact across the PDF page: {row["page_id"]}')
    return dict(pdf_readable=True, embedded_jpeg_bytes_match_outputs=True,
                page_dimensions_match_images=True, page_order_matches_selection=True,
                full_page_image_placement_verified=True, cover_bookmarks_verified=True,
                jpeg_reencoded=False)
