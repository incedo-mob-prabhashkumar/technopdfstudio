import { CdkDrag, CdkDropList, CdkDragDrop, moveItemInArray } from '@angular/cdk/drag-drop';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiDocumentMetadata, ApiDocumentSummary, ApiPageObject, LocalApiService, apiErrorMessage } from './local-api.service';
import { PdfLayout, PdfViewerComponent } from './pdf-viewer.component';
import { HOSTED_API_BASE_URL, isHostedStudio } from './deployment-config';

interface WorkspaceTab { id: string; label: string; icon: string; }
type ToolboxFilter = 'All' | 'Featured' | 'Favorites' | 'Recent' | 'Pages' | 'Annotate' | 'Optimize' | 'Security' | 'Export' | 'Append';
interface ToolboxTool { id: string; label: string; description: string; category: ToolboxFilter; featured?: boolean; requiresDocument?: boolean; }
type MetadataRemovalOptions = Record<'remove_title' | 'remove_author' | 'remove_subject' | 'remove_keywords' | 'remove_creator' | 'remove_producer' | 'remove_creation_date' | 'remove_modification_date' | 'remove_xmp', boolean>;

const TOOLBOX_TOOLS: ToolboxTool[] = [
  { id: 'open', label: 'Open PDF', description: 'Add a PDF to the current workspace.', category: 'Append', featured: true },
  { id: 'create', label: 'Create blank PDF', description: 'Start a new one-page PDF.', category: 'Append', featured: true },
  { id: 'images-to-pdf', label: 'Images to PDF', description: 'Create one PDF page per PNG, JPEG, WebP, BMP, or TIFF image.', category: 'Append', featured: true },
  { id: 'merge', label: 'Merge open PDFs', description: 'Combine open documents in tab order.', category: 'Append', requiresDocument: true },
  { id: 'insert', label: 'Insert blank page', description: 'Insert a blank page before the current page.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'duplicate', label: 'Duplicate page', description: 'Duplicate the current page.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'move-up', label: 'Move page up', description: 'Move the current page one position earlier.', category: 'Pages', requiresDocument: true },
  { id: 'move-down', label: 'Move page down', description: 'Move the current page one position later.', category: 'Pages', requiresDocument: true },
  { id: 'reverse-pages', label: 'Reverse pages', description: 'Reverse the order of all pages in the current PDF.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'rotate-selected', label: 'Rotate selected pages', description: 'Rotate chosen pages by 90°, 180°, or 270° clockwise or counterclockwise.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'rotate', label: 'Rotate page', description: 'Rotate the current page by 90 degrees.', category: 'Pages', requiresDocument: true },
  { id: 'delete-page', label: 'Delete page', description: 'Delete the current page after confirmation.', category: 'Pages', requiresDocument: true },
  { id: 'remove-blank-pages', label: 'Remove Blank Pages', description: 'Detect low-entropy blank pages from bounded PDFium renders and remove them.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'extract', label: 'Extract pages', description: 'Create a new PDF from selected pages.', category: 'Pages', requiresDocument: true },
  { id: 'split', label: 'Split PDF', description: 'Split a document into selected page ranges.', category: 'Pages', requiresDocument: true },
  { id: 'divide-pages', label: 'Divide pages', description: 'Split each page into halves or a reading-order grid.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'crop-pages', label: 'Crop PDF', description: 'Trim page margins on the current page or every page.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'view-metadata', label: 'View Metadata', description: 'Inspect PDF title, author, dates, keywords, version and page sizes.', category: 'Pages', featured: true, requiresDocument: true },
  { id: 'edit-metadata', label: 'Edit Metadata', description: 'Change title, author, subject, keywords and standard PDF Info fields.', category: 'Pages', requiresDocument: true },
  { id: 'remove-metadata', label: 'Remove Metadata', description: 'Strip selected document Info fields, dates and catalog XMP.', category: 'Security', featured: true, requiresDocument: true },
  { id: 'compress-pdf', label: 'Compress PDF', description: 'Recompress PDF streams and optionally optimize embedded images or remove metadata; preserves vector text.', category: 'Optimize', featured: true, requiresDocument: true },
  { id: 'add-text', label: 'Add text', description: 'Place a text run using PDF-point coordinates.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'add-image', label: 'Add image', description: 'Place a PNG, JPEG, WebP, BMP, or TIFF image on the current page.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'add-shape', label: 'Add shape', description: 'Add a rectangle, ellipse, or line.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'add-link', label: 'Add link', description: 'Add a clickable HTTP, HTTPS, or email link to a page area.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'add-sticky-note', label: 'Add sticky note', description: 'Add a review note annotation to the current page.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'page-numbers', label: 'Page numbers', description: 'Add centered page numbers to every page.', category: 'Annotate', requiresDocument: true },
  { id: 'header-footer', label: 'Header & Footer', description: 'Add left, centered, or right text at the top or bottom of selected pages.', category: 'Annotate', requiresDocument: true },
  { id: 'add-watermark', label: 'Add Watermark', description: 'Add centered, translucent text over selected pages.', category: 'Annotate', requiresDocument: true },
  { id: 'add-stamp', label: 'Add Stamp', description: 'Draw a preset, colored stamp on selected pages.', category: 'Annotate', requiresDocument: true },
  { id: 'background-color', label: 'Page Background Color', description: 'Add a colored background beneath content on selected pages.', category: 'Annotate', requiresDocument: true },
  { id: 'invert-colors', label: 'Invert Page Colors', description: 'Rasterize selected pages and invert their visible colors.', category: 'Annotate', requiresDocument: true },
  { id: 'pdf-to-greyscale', label: 'PDF to Greyscale', description: 'Convert selected pages to grayscale with luminosity, average, or lightness at 1–3 pixels per point.', category: 'Export', featured: true, requiresDocument: true },
  { id: 'bookmark', label: 'Add Bookmark', description: 'Add a PDF outline entry linked to a selected page.', category: 'Annotate', requiresDocument: true },
  { id: 'remove-annotations', label: 'Remove Annotations', description: 'Remove all comment, highlight, shape, and link annotations from every page.', category: 'Annotate', requiresDocument: true },
  { id: 'form-filler', label: 'Fill PDF Form', description: 'Inspect and fill supported text, checkbox, radio, and dropdown AcroForm fields.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'form-creator', label: 'Create PDF Form Fields', description: 'Add text, checkbox, radio, or dropdown widgets to a PDF page.', category: 'Annotate', featured: true, requiresDocument: true },
  { id: 'search', label: 'Find text', description: 'Search extracted PDF text by page.', category: 'Export', featured: true, requiresDocument: true },
  { id: 'export-text', label: 'Export text', description: 'Save text from selected pages.', category: 'Export', requiresDocument: true },
  { id: 'export-png', label: 'PDF to PNG', description: 'Export selected PDF pages as PNG images in a ZIP.', category: 'Export', featured: true, requiresDocument: true },
  { id: 'export-jpeg', label: 'PDF to JPEG', description: 'Export selected PDF pages as JPEG images in a ZIP.', category: 'Export', featured: true, requiresDocument: true },
  { id: 'export-webp', label: 'PDF to WebP', description: 'Export selected PDF pages as WebP images in a ZIP.', category: 'Export', requiresDocument: true },
  { id: 'export-bmp', label: 'PDF to BMP', description: 'Export selected PDF pages as BMP images in a ZIP.', category: 'Export', requiresDocument: true },
  { id: 'export-tiff', label: 'PDF to TIFF', description: 'Export selected PDF pages as TIFF images in a ZIP.', category: 'Export', requiresDocument: true },
  { id: 'download', label: 'Save & Export', description: 'Download the current PDF session.', category: 'Export', requiresDocument: true },
  { id: 'undo', label: 'Undo', description: 'Undo the last supported session change.', category: 'Pages', requiresDocument: true },
  { id: 'redo', label: 'Redo', description: 'Redo the last undone session change.', category: 'Pages', requiresDocument: true },
];

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [CdkDrag, CdkDropList, FormsModule, PdfViewerComponent],
  selector: 'app-root',
  styleUrl: './app.scss',
  templateUrl: './app.html',
})
export class App {
  private readonly api = inject(LocalApiService);
  protected readonly workspaces: WorkspaceTab[] = [
    { id: 'home', label: 'Home', icon: 'book-open' },
    { id: 'organize', label: 'Organize', icon: 'rows-3' },
    { id: 'edit', label: 'Edit', icon: 'text-select' },
    { id: 'convert', label: 'Convert', icon: 'replace' },
    { id: 'secure', label: 'Secure', icon: 'settings-2' },
  ];
  protected readonly documents = signal<ApiDocumentSummary[]>([]);
  protected readonly selectedId = signal<string | null>(null);
  protected readonly workspace = signal('home');
  protected readonly activePanel = signal<'properties' | 'pages' | 'objects' | 'convert' | 'secure' | null>('properties');
  protected readonly pageObjects = signal<ApiPageObject[]>([]);
  protected readonly page = signal(1);
  protected readonly pdfBlob = signal<Blob | null>(null);
  protected readonly layout = signal<PdfLayout>('single');
  protected readonly zoomScale = signal(1);
  protected readonly fitWidth = signal(true);
  protected readonly viewerError = signal('');
  protected readonly connected = signal(false);
  protected readonly busy = signal(false);
  protected readonly dark = signal(true);
  protected readonly menuOpen = signal(false);
  protected readonly toolboxCollapsed = signal(false);
  protected readonly toolboxQuery = signal('');
  protected readonly toolboxFilter = signal<ToolboxFilter>('All');
  protected readonly favoriteTools = signal<string[]>([]);
  protected readonly recentTools = signal<string[]>([]);
  protected readonly hostedStudio = isHostedStudio();
  protected readonly baseUrl = signal(this.hostedStudio ? HOSTED_API_BASE_URL : 'http://127.0.0.1:8817');
  protected readonly token = signal('');
  protected readonly message = signal('Connect to the optional TechnoPDF API to open or create a document.');
  protected readonly error = signal('');
  protected readonly confirmationMessage = signal<string | null>(null);
  private confirmationResolver: ((approved: boolean) => void) | null = null;
  protected readonly promptTitle = signal('');
  protected readonly promptMessage = signal('');
  protected readonly promptValue = signal('');
  protected readonly promptOpen = signal(false);
  private promptResolver: ((value: string | null) => void) | null = null;
  protected readonly commandQuery = signal('');
  protected readonly shapeType = signal<'rectangle' | 'ellipse' | 'line'>('rectangle');
  protected readonly editorDialog = signal<'image' | 'images-to-pdf' | 'transform-image' | 'shape' | 'transform-shape' | 'link' | 'compress' | null>(null);
  protected readonly pendingImage = signal<File | null>(null);
  protected readonly pendingImagePdfFiles = signal<File[] | null>(null);
  protected readonly imagePdfPageSize = signal<'fit' | 'a3' | 'a4' | 'a5' | 'letter' | 'legal'>('a4');
  protected readonly imagePdfOrientation = signal<'auto' | 'portrait' | 'landscape'>('auto');
  protected readonly imagePdfMargin = signal('36');
  protected readonly imagePdfDpi = signal('150');
  protected readonly imagePdfScaleToFit = signal(true);
  protected readonly compressQuality = signal<'low' | 'medium' | 'high'>('medium');
  protected readonly compressOptimizeImages = signal(true);
  protected readonly compressRemoveMetadata = signal(false);
  protected readonly selectedImageObject = signal<ApiPageObject | null>(null);
  protected readonly selectedShapeObject = signal<ApiPageObject | null>(null);
  protected readonly imageX = signal('72');
  protected readonly imageY = signal('72');
  protected readonly imageWidth = signal('180');
  protected readonly imageHeight = signal('');
  protected readonly shapeX = signal('72');
  protected readonly shapeY = signal('72');
  protected readonly shapeWidth = signal('180');
  protected readonly shapeHeight = signal('100');
  protected readonly linkUrl = signal('https://');
  protected readonly pdfMetadata = signal<ApiDocumentMetadata | null>(null);
  protected readonly metadataEditing = signal(false);
  protected readonly metadataDraft = signal({ title: '', author: '', subject: '', keywords: '', creator: '', producer: '' });
  protected readonly metadataRemovalOpen = signal(false);
  protected readonly metadataRemovalOptions = signal<MetadataRemovalOptions>({
    remove_title: true, remove_author: true, remove_subject: true, remove_keywords: true,
    remove_creator: true, remove_producer: true, remove_creation_date: true,
    remove_modification_date: true, remove_xmp: true,
  });
  protected readonly selectedDocument = computed(() => this.documents().find((d) => d.document_id === this.selectedId()) ?? null);
  protected readonly documentTitle = computed(() => this.selectedDocument() ? `Document ${this.selectedDocument()!.document_id.slice(0, 8)}` : 'No document open');
  protected readonly filteredCommands = computed(() => {
    const q = this.commandQuery().trim().toLowerCase();
    return ['Open PDF', 'Create blank PDF', 'Images to PDF', 'Merge open PDFs', 'Split PDF', 'Divide pages', 'Crop PDF', 'View Metadata', 'Edit Metadata', 'Remove Metadata', 'Extract pages', 'Search text', 'Export text', 'Export pages as PNG', 'Export pages as JPEG', 'Export pages as WebP', 'Export pages as BMP', 'Export pages as TIFF', 'Insert blank page', 'Duplicate page', 'Move page up', 'Move page down', 'Reverse pages', 'Rotate page', 'Rotate selected pages', 'Delete page', 'Add text', 'Add image', 'Add shape', 'Add link', 'Undo', 'Redo', 'Download current PDF', 'Close document'].filter((item) => item.toLowerCase().includes(q));
  });
  protected readonly filteredToolboxTools = computed(() => {
    const query = this.toolboxQuery().trim().toLowerCase();
    const filter = this.toolboxFilter();
    return TOOLBOX_TOOLS.filter((tool) => {
      const matchesFilter = filter === 'All'
        || (filter === 'Featured' && tool.featured)
        || (filter === 'Favorites' && this.favoriteTools().includes(tool.id))
        || (filter === 'Recent' && this.recentTools().includes(tool.id))
        || tool.category === filter;
      return matchesFilter && (!query || `${tool.label} ${tool.description}`.toLowerCase().includes(query));
    });
  });

  constructor() {
    if (typeof window !== 'undefined' && window.matchMedia('(max-width: 780px)').matches) {
      this.activePanel.set(null);
    }
  }

  protected async connect(): Promise<void> {
    if (this.hostedStudio && this.token().trim().length < 32) {
      this.error.set('Enter the hosted API access token (at least 32 characters).');
      return;
    }
    await this.run(async () => {
      this.documents.set(await this.api.listDocuments(this.baseUrl(), this.token()));
      this.connected.set(true);
      const doc = this.documents()[0];
      if (doc) {
        this.selectedId.set(doc.document_id);
        await this.loadDocument(doc);
      }
      this.message.set(this.hostedStudio ? 'Connected. PDF work runs temporarily on Render.' : 'Connected to the loopback API.');
    });
  }

  protected async refresh(): Promise<void> {
    await this.run(async () => {
      this.documents.set(await this.api.listDocuments(this.baseUrl(), this.token()));
      this.message.set('Document list refreshed.');
    });
  }

  protected async createBlank(): Promise<void> {
    if (!await this.confirm('Create a new blank PDF?')) return;
    await this.run(async () => {
      const doc = await this.api.createBlank(this.baseUrl(), this.token());
      this.documents.update((items) => [...items, doc]);
      this.selectedId.set(doc.document_id);
      this.page.set(1);
      await this.loadDocument(doc);
      this.message.set('Blank PDF created.');
    });
  }

  protected async openFile(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    if (!this.connected()) {
      this.error.set('Connect to the API before opening a PDF.');
      return;
    }
    if (this.hostedStudio && file.size > 20 * 1024 * 1024) {
      this.error.set('Hosted API uploads are limited to 20 MiB per PDF.');
      return;
    }
    if (this.hostedStudio && !await this.confirm('Upload this PDF to Render for processing? The original file on your device will not be changed. Render keeps working files temporarily; a restart or idle sleep clears them.')) return;
    await this.run(async () => {
      const doc = await this.api.uploadPdf(this.baseUrl(), this.token(), file);
      this.documents.update((items) => [...items, doc]);
      this.selectedId.set(doc.document_id);
      this.page.set(1);
      this.pdfBlob.set(file);
      this.viewerError.set('');
      this.message.set(`Opened ${file.name}.`);
    });
  }

  protected async download(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    await this.run(async () => {
      const blob = await this.api.downloadPdf(this.baseUrl(), this.token(), doc.document_id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'technopdf-document.pdf';
      link.click();
      URL.revokeObjectURL(url);
      this.message.set('PDF downloaded.');
    });
  }

  protected async viewMetadata(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    await this.run(async () => {
      const metadata = await this.api.getMetadata(this.baseUrl(), this.token(), doc.document_id);
      this.pdfMetadata.set(metadata);
      this.activePanel.set('properties');
      this.message.set('PDF metadata loaded.');
    });
  }

  protected downloadMetadataJson(): void {
    const metadata = this.pdfMetadata();
    if (!metadata) return;
    this.saveBlob(new Blob([JSON.stringify(metadata, null, 2)], { type: 'application/json' }), 'technopdf-metadata.json');
    this.message.set('Metadata JSON downloaded.');
  }

  protected updateMetadataDraft(key: keyof ReturnType<typeof this.metadataDraft>, value: string): void {
    this.metadataDraft.update((draft) => ({ ...draft, [key]: value }));
  }

  protected async startMetadataEdit(): Promise<void> {
    if (!this.pdfMetadata()) await this.viewMetadata();
    const metadata = this.pdfMetadata();
    if (!metadata) return;
    this.metadataDraft.set({
      title: metadata.title ?? '',
      author: metadata.author ?? '',
      subject: metadata.subject ?? '',
      keywords: metadata.keywords ?? '',
      creator: metadata.creator ?? '',
      producer: metadata.producer ?? '',
    });
    this.metadataEditing.set(true);
  }

  protected async saveMetadataEdit(): Promise<void> {
    const draft = this.metadataDraft();
    if (!await this.confirm('Rewrite this PDF to update its metadata? The original file remains unchanged; digital signatures cannot be preserved by a rewrite.')) return;
    await this.mutate('metadata_set', {
      title: draft.title,
      author: draft.author,
      subject: draft.subject,
      keywords: draft.keywords.split(',').map((item) => item.trim()).filter(Boolean),
      creator: draft.creator,
      producer: draft.producer,
    }, 'PDF metadata updated.');
    this.metadataEditing.set(false);
    const doc = this.selectedDocument();
    if (doc) await this.run(async () => this.pdfMetadata.set(await this.api.getMetadata(this.baseUrl(), this.token(), doc.document_id)));
  }

  protected async startMetadataRemoval(): Promise<void> {
    if (!this.pdfMetadata()) await this.viewMetadata();
    if (!this.pdfMetadata()) return;
    this.metadataRemovalOptions.set({
      remove_title: true, remove_author: true, remove_subject: true, remove_keywords: true,
      remove_creator: true, remove_producer: true, remove_creation_date: true,
      remove_modification_date: true, remove_xmp: true,
    });
    this.metadataEditing.set(false);
    this.metadataRemovalOpen.set(true);
  }

  protected setMetadataRemovalOption(key: keyof MetadataRemovalOptions, value: boolean): void {
    this.metadataRemovalOptions.update((options) => ({ ...options, [key]: value }));
  }

  protected selectMetadataRemovalOptions(selected: boolean): void {
    const options = this.metadataRemovalOptions();
    this.metadataRemovalOptions.set(Object.fromEntries(Object.keys(options).map((key) => [key, selected])) as MetadataRemovalOptions);
  }

  protected async removeMetadata(): Promise<void> {
    const options = this.metadataRemovalOptions();
    if (!Object.values(options).some(Boolean)) {
      this.error.set('Select at least one metadata field to remove.');
      return;
    }
    if (!await this.confirm('Rewrite this PDF to remove the selected document-level metadata? Page content stays in place; signatures cannot be preserved by a rewrite.')) return;
    await this.mutate('metadata_remove', options, 'Selected document-level metadata removed.');
    this.metadataRemovalOpen.set(false);
    const doc = this.selectedDocument();
    if (doc) await this.run(async () => this.pdfMetadata.set(await this.api.getMetadata(this.baseUrl(), this.token(), doc.document_id)));
  }

  protected async runPageCommand(name: 'page_insert_blank' | 'page_duplicate' | 'page_rotate' | 'page_delete' | 'page_move', direction = 0): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const page = this.page();
    const pageOrder = Array.from({ length: doc.page_count }, (_, index) => index + 1);
    let args: Record<string, unknown>;
    let label: string;
    if (name === 'page_insert_blank') {
      args = { at: page };
      label = `Insert a blank page before page ${page}?`;
    } else if (name === 'page_duplicate') {
      args = { page_numbers: [page], at: page + 1 };
      label = `Duplicate page ${page}?`;
    } else if (name === 'page_rotate') {
      args = { page_numbers: [page], degrees: 90 };
      label = `Rotate page ${page} clockwise by 90°?`;
    } else if (name === 'page_delete') {
      args = { page_numbers: [page] };
      label = `Delete page ${page}? This cannot be undone after the session is closed.`;
    } else {
      const target = page - 1 + direction;
      if (target < 0 || target >= pageOrder.length) return;
      [pageOrder[page - 1], pageOrder[target]] = [pageOrder[target], pageOrder[page - 1]];
      args = { page_order: pageOrder };
      label = `Move page ${page} ${direction < 0 ? 'up' : 'down'}?`;
    }
    if (!await this.confirm(label)) return;
    await this.mutate(name, args, `${name.replaceAll('_', ' ')} complete.`);
    if (name === 'page_insert_blank') this.setPage(page);
    else if (name === 'page_duplicate') this.setPage(page + 1);
    else if (name === 'page_delete') this.setPage(Math.max(1, Math.min(page, this.pageCount())));
    else if (name === 'page_move') this.setPage(page + direction);
  }

  protected async reversePages(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc || doc.page_count < 2) {
      this.error.set('Reverse pages requires a PDF with at least two pages.');
      return;
    }
    if (!await this.confirm(`Reverse all ${doc.page_count} pages? The current document will be reordered.`)) return;
    const pageOrder = Array.from({ length: doc.page_count }, (_, index) => doc.page_count - index);
    await this.mutate('page_move', { page_order: pageOrder }, 'Page order reversed.');
    this.setPage(doc.page_count - this.page() + 1);
  }

  protected async dividePages(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const options = [
      'vertical — left and right halves',
      'horizontal — top and bottom halves',
      'grid-2x2 — four sections per page',
      'grid-3x3 — nine sections per page',
    ];
    const choice = await this.requestInput('Divide pages', `Choose a layout:\n${options.join('\n')}`, 'vertical');
    if (choice === null) return;
    const divisionType = choice.trim().toLowerCase();
    if (!['vertical', 'horizontal', 'grid-2x2', 'grid-3x3'].includes(divisionType)) {
      this.error.set('Choose vertical, horizontal, grid-2x2, or grid-3x3.');
      return;
    }
    const factor = divisionType === 'grid-3x3' ? 9 : divisionType === 'grid-2x2' ? 4 : 2;
    if (!await this.confirm(`Divide all ${doc.page_count} pages into ${factor} sections each? Output is ordered top-left to bottom-right.`)) return;
    await this.mutate('page_divide', { division_type: divisionType }, `Divided ${doc.page_count} pages into ${doc.page_count * factor} pages.`);
    this.setPage((this.page() - 1) * factor + 1);
  }

  protected async cropPages(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const value = await this.requestInput(
      'Crop PDF',
      'Enter margins in PDF points as top,bottom,left,right (example: 20,20,20,20), then optionally add ;all to apply to every page. Otherwise only the current page is cropped.',
      '20,20,20,20;all',
    );
    if (value === null) return;
    const [marginText, pageMode = 'current'] = value.split(';', 2).map((part) => part.trim());
    const margins = marginText.split(',').map((part) => Number(part.trim()));
    if (margins.length !== 4 || margins.some((n) => !Number.isFinite(n) || n < 0 || n > 14400) || margins.every((n) => n === 0) || !['all', 'current'].includes(pageMode.toLowerCase())) {
      this.error.set('Enter four margins from 0 to 14400 points and use ;all or ;current. At least one margin must be positive.');
      return;
    }
    const pageNumbers = pageMode.toLowerCase() === 'all' ? Array.from({ length: doc.page_count }, (_, i) => i + 1) : [this.page()];
    if (!await this.confirm(`Crop ${pageNumbers.length === 1 ? 'page ' + pageNumbers[0] : 'all ' + doc.page_count + ' pages'} by ${margins.join('/')} points? This changes the visible CropBox; content outside it is retained in the PDF.`)) return;
    await this.mutate('page_crop', { page_numbers: pageNumbers, top: margins[0], bottom: margins[1], left: margins[2], right: margins[3] }, `Cropped ${pageNumbers.length} page${pageNumbers.length === 1 ? '' : 's'} using PDF view-box margins.`);
  }

  protected async removeBlankPages(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const value = await this.requestInput('Remove Blank Pages', 'Blankness threshold from 90 to 99.9. Higher values remove only cleaner pages; 99 is the PDFCraft default.', '99');
    if (value === null) return;
    const threshold = Number(value.trim());
    if (!Number.isFinite(threshold) || threshold < 90 || threshold > 99.9) {
      this.error.set('Enter a blankness threshold from 90 to 99.9.');
      return;
    }
    if (!await this.confirm(`Render and analyze all ${doc.page_count} pages at threshold ${threshold}? Low-entropy pages will be removed. Light scans may be classified as blank; you can undo this session change.`)) return;
    await this.mutate('remove_blank_pages', { threshold }, 'Blank-page analysis complete.');
    const removed = doc.page_count - (this.selectedDocument()?.page_count ?? doc.page_count);
    this.message.set(removed > 0 ? `Removed ${removed} blank page${removed === 1 ? '' : 's'}.` : 'No pages met the selected blankness threshold.');
  }

  protected async addBookmark(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const title = await this.requestInput('Add PDF Bookmark', 'Enter the title for this outline item:', 'Chapter');
    if (title === null) return;
    if (!title.trim() || title.trim().length > 500) {
      this.error.set('Enter a bookmark title from 1 to 500 characters.');
      return;
    }
    const pageValue = await this.requestInput('Bookmark Target Page', `Enter a page number from 1 to ${doc.page_count}:`, String(this.page()));
    if (pageValue === null) return;
    const pageNumber = Number(pageValue.trim());
    if (!Number.isInteger(pageNumber) || pageNumber < 1 || pageNumber > doc.page_count) {
      this.error.set(`Enter a whole page number from 1 to ${doc.page_count}.`);
      return;
    }
    if (!await this.confirm(`Add the bookmark “${title.trim()}” to page ${pageNumber}? The original file remains unchanged.`)) return;
    await this.mutate('bookmark_add', { title: title.trim(), page_number: pageNumber }, `Added bookmark “${title.trim()}” to page ${pageNumber}.`);
  }

  protected async removeAnnotations(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    if (!await this.confirm(`Remove all annotations from all ${doc.page_count} pages, including comments, highlights and links? This does not remove matching content drawn directly into the page.`)) return;
    await this.mutate('annotations_remove', {}, 'Removed annotations from every page.');
  }

  protected async rotateSelectedPages(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const selection = await this.requestInput(
      'Rotate selected pages',
      `Pages to rotate (1-${doc.page_count}; example: 1,3-5):`,
      String(this.page()),
    );
    if (!selection?.trim()) return;
    const pageNumbers = this.parsePageSelection(selection, doc.page_count);
    if (!pageNumbers) {
      this.error.set(`Enter unique page numbers between 1 and ${doc.page_count}.`);
      return;
    }
    const angle = await this.requestInput('Rotate selected pages', 'Clockwise angle in degrees (90, 180, 270; negative values rotate counterclockwise):', '90');
    if (angle === null) return;
    const degrees = Number(angle);
    if (!Number.isInteger(degrees) || degrees === 0 || Math.abs(degrees) > 270 || degrees % 90 !== 0) {
      this.error.set('Enter 90, 180, 270, -90, -180, or -270 degrees.');
      return;
    }
    if (!await this.confirm(`Rotate page(s) ${pageNumbers.join(', ')} by ${degrees}°?`)) return;
    await this.mutate('page_rotate', { page_numbers: pageNumbers, degrees }, `Rotated ${pageNumbers.length} page(s) by ${degrees}°.`);
  }

  protected async addStickyNote(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const contents = await this.requestInput('Add sticky note', 'Enter the review note text (up to 8000 characters):');
    if (!contents?.trim()) return;
    const position = await this.requestInput(
      'Place sticky note',
      `Enter X,Y in PDF points from the page’s lower-left corner (note is 20 × 20 pt; page ${this.page()}).`,
      '72,700',
    );
    if (position === null) return;
    const coordinates = position.split(',').map((value) => Number(value.trim()));
    if (coordinates.length !== 2 || coordinates.some((value) => !Number.isFinite(value) || value < 0 || value > 14_400)) {
      this.error.set('Enter two finite page coordinates from 0 to 14400, separated by a comma.');
      return;
    }
    if (!await this.confirm(`Add this sticky note to page ${this.page()} at ${coordinates[0]}, ${coordinates[1]} points?`)) return;
    await this.mutate('sticky_note_add', {
      page_number: this.page(), x: coordinates[0], y: coordinates[1], contents: contents.trim(), author: 'TechnoPDF Studio',
    }, 'Sticky note added to the current page.');
  }

  protected async addText(): Promise<void> {
    const text = await this.requestInput('Add text', 'Text to add (Base-14 Helvetica, WinAnsi characters):');
    if (!text?.trim()) return;
    const xValue = await this.requestInput('Add text', 'Horizontal position in PDF points (origin at bottom-left):', '72');
    const yValue = await this.requestInput('Add text', 'Vertical position in PDF points (origin at bottom-left):', '720');
    const sizeValue = await this.requestInput('Add text', 'Font size in points:', '18');
    if (xValue === null || yValue === null || sizeValue === null) return;
    const x = Number(xValue); const y = Number(yValue); const font_size = Number(sizeValue);
    if (![x, y, font_size].every(Number.isFinite)) {
      this.error.set('Enter numeric PDF point coordinates and font size.');
      return;
    }
    if (!await this.confirm(`Add text to page ${this.page()} at (${x}, ${y})?`)) return;
    await this.mutate('text_add', { page_number: this.page(), text, x, y, font_size }, 'Text added.');
  }

  protected async addPageNumbers(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const startValue = await this.requestInput('Page numbers', 'First printed page number:', '1');
    if (startValue === null) return;
    const prefix = await this.requestInput('Page numbers', 'Optional text before each number:', '');
    if (prefix === null) return;
    const suffix = await this.requestInput('Page numbers', 'Optional text after each number:', '');
    if (suffix === null) return;
    const start_number = Number(startValue);
    if (!Number.isInteger(start_number) || start_number < 1 || start_number > 1_000_000) {
      this.error.set('Enter a whole starting page number between 1 and 1000000.');
      return;
    }
    if (!await this.confirm(`Add page numbers to all ${doc.page_count} pages? This places text at the bottom center.`)) return;
    await this.mutate('page_numbers_add', {
      page_numbers: Array.from({ length: doc.page_count }, (_, index) => index + 1),
      start_number, prefix, suffix, font_size: 10, margin: 24,
    }, 'Page numbers added to every page.');
  }

  protected async addHeaderFooter(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const fields = [
      ['header_left', 'Header left'], ['header_center', 'Header center'], ['header_right', 'Header right'],
      ['footer_left', 'Footer left'], ['footer_center', 'Footer center'], ['footer_right', 'Footer right'],
    ] as const;
    const values: Record<string, string> = {};
    for (const [key, label] of fields) {
      const value = await this.requestInput('Header & Footer', `${label} text (optional; {page}, {total}, {date} placeholders supported):`, '');
      if (value === null) return;
      values[key] = value;
    }
    if (!Object.values(values).some((value) => value.trim())) {
      this.error.set('Enter at least one header or footer field.');
      return;
    }
    const selection = await this.requestInput('Header & Footer Pages', `Pages to mark (1-${doc.page_count}; example: 1,3-5):`, `1-${doc.page_count}`);
    if (selection === null) return;
    const page_numbers = this.parsePageSelection(selection, doc.page_count);
    if (!page_numbers) {
      this.error.set(`Enter unique pages between 1 and ${doc.page_count}, such as 1,3-5.`);
      return;
    }
    const sizeValue = await this.requestInput('Header & Footer Font Size', 'Font size in points (8–18):', '10');
    if (sizeValue === null) return;
    const font_size = Number(sizeValue);
    if (!Number.isFinite(font_size) || font_size < 8 || font_size > 18) {
      this.error.set('Enter a font size from 8 to 18 points.');
      return;
    }
    const skip = await this.confirm('Skip the first page (cover page)?');
    if (!await this.confirm(`Add headers/footers to pages ${page_numbers.join(', ')} at ${font_size} pt?`)) return;
    await this.mutate('header_footer_add', { ...values, page_numbers, font_size, margin: 30, skip_first_page: skip }, 'Headers and footers added.');
  }

  protected async addPresetStamp(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const presetValue = await this.requestInput('Add Stamp', 'Choose a preset: CONFIDENTIAL, APPROVED, DRAFT, URGENT, FINAL, or VOID.', 'CONFIDENTIAL');
    if (presetValue === null) return;
    const preset = presetValue.trim().toUpperCase();
    const presets = ['CONFIDENTIAL', 'APPROVED', 'DRAFT', 'URGENT', 'FINAL', 'VOID'];
    if (!presets.includes(preset)) {
      this.error.set(`Choose one of: ${presets.join(', ')}.`);
      return;
    }
    const selection = await this.requestInput('Stamp Pages', `Pages to stamp (1-${doc.page_count}; example: 1,3-5):`, `1-${doc.page_count}`);
    if (selection === null) return;
    const page_numbers = this.parsePageSelection(selection, doc.page_count);
    if (!page_numbers) {
      this.error.set(`Enter unique pages between 1 and ${doc.page_count}, such as 1,3-5.`);
      return;
    }
    const positionValue = await this.requestInput('Stamp Position', 'Choose center, top-right, or bottom-right:', 'center');
    if (positionValue === null) return;
    const position = positionValue.trim().toLowerCase();
    if (!['center', 'top-right', 'bottom-right'].includes(position)) {
      this.error.set('Choose center, top-right, or bottom-right.');
      return;
    }
    const opacityValue = await this.requestInput('Stamp Opacity', 'Opacity from 0 to 1:', '0.7');
    if (opacityValue === null) return;
    const opacity = Number(opacityValue);
    if (!Number.isFinite(opacity) || opacity < 0 || opacity > 1) {
      this.error.set('Enter an opacity from 0 to 1.');
      return;
    }
    if (!await this.confirm(`Add a ${preset} stamp to page${page_numbers.length === 1 ? '' : 's'} ${page_numbers.join(', ')} at ${position}? It will be painted into page content.`)) return;
    await this.mutate('stamp_add', { page_numbers, preset, position, opacity }, `${preset} stamp added to ${page_numbers.length} page${page_numbers.length === 1 ? '' : 's'}.`);
  }

  protected async addPageBackground(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const colorValue = await this.requestInput('Page Background Color', 'Hex color to paint behind page content (example: #FDF6E2):', '#FDF6E2');
    if (colorValue === null) return;
    if (!/^#[0-9a-fA-F]{6}$/.test(colorValue.trim())) {
      this.error.set('Enter a six-digit hex color such as #FDF6E2.');
      return;
    }
    const selection = await this.requestInput('Background Pages', `Pages to color (1-${doc.page_count}; example: 1,3-5):`, `1-${doc.page_count}`);
    if (selection === null) return;
    const page_numbers = this.parsePageSelection(selection, doc.page_count);
    if (!page_numbers) {
      this.error.set(`Enter unique pages between 1 and ${doc.page_count}, such as 1,3-5.`);
      return;
    }
    const opacityValue = await this.requestInput('Background Opacity', 'Opacity from 0 to 1 (PDFCraft default is 0.8):', '0.8');
    if (opacityValue === null) return;
    const opacity = Number(opacityValue);
    if (!Number.isFinite(opacity) || opacity < 0 || opacity > 1) {
      this.error.set('Enter an opacity from 0 to 1.');
      return;
    }
    const hex = colorValue.trim();
    const color = [Number.parseInt(hex.slice(1, 3), 16), Number.parseInt(hex.slice(3, 5), 16), Number.parseInt(hex.slice(5, 7), 16)].map((channel) => channel / 255);
    if (!await this.confirm(`Paint ${hex} behind the content on pages ${page_numbers.join(', ')} at ${Math.round(opacity * 100)}% opacity?`)) return;
    await this.mutate('background_add', { page_numbers, color, opacity }, `Background color applied to ${page_numbers.length} page${page_numbers.length === 1 ? '' : 's'}.`);
  }

  protected async invertPageColors(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const selection = await this.requestInput('Invert Page Colors', `Pages to invert (1-${doc.page_count}; example: 1,3-5):`, `1-${doc.page_count}`);
    if (selection === null) return;
    const page_numbers = this.parsePageSelection(selection, doc.page_count);
    if (!page_numbers) {
      this.error.set(`Enter unique pages between 1 and ${doc.page_count}, such as 1,3-5.`);
      return;
    }
    const scaleValue = await this.requestInput('Invert Quality', 'Render scale in pixels per PDF point (0.5–3; higher is sharper, slower, and uses more memory):', '3');
    if (scaleValue === null) return;
    const scale = Number(scaleValue);
    if (!Number.isFinite(scale) || scale < 0.5 || scale > 3) {
      this.error.set('Enter a render scale from 0.5 to 3.');
      return;
    }
    const pageLabel = page_numbers.length === 1 ? 'page' : 'pages';
    if (!await this.confirm(`Invert the visible colors on ${page_numbers.length} ${pageLabel}? Selected pages will be flattened to images, so text is no longer searchable and vector objects are no longer editable. PDFs with annotations, forms, or signatures are refused. Undo is available in this session.`)) return;
    await this.mutate('invert_colors', { page_numbers, scale }, `Colors inverted on ${page_numbers.length} ${pageLabel}; the selected content is now raster imagery.`);
  }

  protected async convertToGrayscale(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const selection = await this.requestInput('PDF to Greyscale Pages', `Pages to convert (1-${doc.page_count}; example: 1,3-5). Leave blank for all pages:`, `1-${doc.page_count}`);
    if (selection === null) return;
    const page_numbers = selection.trim() ? this.parsePageSelection(selection, doc.page_count) : [];
    if (page_numbers === null) {
      this.error.set(`Enter unique pages between 1 and ${doc.page_count}, such as 1,3-5, or leave blank for all pages.`);
      return;
    }
    const methodInput = await this.requestInput('Grayscale Method', 'Choose luminosity, average, or lightness:', 'luminosity');
    if (methodInput === null) return;
    const method = methodInput.trim().toLowerCase();
    if (!['luminosity', 'average', 'lightness'].includes(method)) {
      this.error.set('Choose luminosity, average, or lightness.');
      return;
    }
    const scaleInput = await this.requestInput('Grayscale Quality', 'Render scale in pixels per PDF point (1, 2, or 3):', '2');
    if (scaleInput === null) return;
    const scale = Number(scaleInput);
    if (!Number.isInteger(scale) || scale < 1 || scale > 3) {
      this.error.set('Choose a render scale of 1, 2, or 3.');
      return;
    }
    const pageLabel = page_numbers.length ? `${page_numbers.length} selected page${page_numbers.length === 1 ? '' : 's'}` : 'all pages';
    if (!await this.confirm(`Convert ${pageLabel} to grayscale using ${method} at quality scale ${scale}? Converted pages become image-only, so their text is no longer searchable. Other pages retain their original content. Unsupported structures and signed PDFs are refused; undo is available.`)) return;
    await this.mutate('pdf_grayscale', { page_numbers, scale, method }, `Converted ${pageLabel} to grayscale; converted pages are raster images.`);
  }

  protected async fillPdfForm(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    await this.run(async () => {
      const current = await this.api.getRevision(this.baseUrl(), this.token(), doc.document_id);
      const listed = await this.api.executeCommand(
        this.baseUrl(), this.token(), doc.document_id, current.revision, 'pdf_form_fields', {},
      );
      const fields = (listed.result as { fields: Array<{
        name: string; type: string; value: string; options: string[]; read_only: boolean; required: boolean;
        supported: boolean; unsupported_reason: string | null; max_length: number | null;
      }> }).fields;
      const editable = fields.filter((field) => field.supported && !field.read_only);
      const unsupported = fields.filter((field) => !field.supported).length;
      if (!editable.length) {
        this.message.set(fields.length
          ? `No supported editable form fields were found${unsupported ? ` (${unsupported} unsupported field${unsupported === 1 ? '' : 's'}).` : '.'}`
          : 'This PDF has no fillable form fields.');
        return;
      }
      const values: Record<string, string | boolean> = {};
      for (const field of editable) {
        const kind = field.type === 'text' ? 'Text' : field.type === 'checkbox' ? 'Checkbox (enter true or false)' : field.type === 'radio' ? 'Radio choice' : 'Dropdown choice';
        const choices = field.options.length ? ` Available values: ${field.options.join(', ')}.` : '';
        const entered = await this.requestInput(
          `Form field: ${field.name}`,
          `${kind}${field.required ? ' (required)' : ''}.${choices}${field.max_length ? ` Maximum ${field.max_length} characters.` : ''} Leave unchanged by entering the current value.`,
          field.type === 'checkbox' ? (field.value && field.value !== 'Off' ? 'true' : 'false') : field.value,
        );
        if (entered === null) return;
        if (field.type === 'checkbox') {
          const normalized = entered.trim().toLowerCase();
          if (!['true', 'false', 'yes', 'no', 'on', 'off'].includes(normalized)) {
            this.error.set(`Enter true or false for checkbox “${field.name}”.`);
            return;
          }
          const checked = ['true', 'yes', 'on'].includes(normalized);
          if (field.required && !checked) {
            this.error.set(`Required checkbox “${field.name}” must be checked.`);
            return;
          }
          if (checked !== (field.value !== 'Off' && field.value !== '')) values[field.name] = checked;
        } else {
          if (field.required && !entered.trim()) {
            this.error.set(`Required field “${field.name}” cannot be blank.`);
            return;
          }
          if (['radio', 'dropdown'].includes(field.type) && !field.options.includes(entered)) {
            this.error.set(`Choose one of the listed values for “${field.name}”.`);
            return;
          }
          if (entered !== field.value) values[field.name] = entered;
        }
      }
      const names = Object.keys(values);
      if (!names.length) {
        this.message.set('No form field values changed.');
        return;
      }
      const unsupportedNote = unsupported ? ` ${unsupported} unsupported field${unsupported === 1 ? ' was' : 's were'} left unchanged.` : '';
      if (!await this.confirm(`Fill ${names.length} form field${names.length === 1 ? '' : 's'} (${names.join(', ')})? This rewrites the PDF; any existing digital signature is refused.${unsupportedNote}`)) return;
      const updated = await this.api.executeCommand(
        this.baseUrl(), this.token(), doc.document_id, current.revision, 'pdf_form_fill', { fields: values },
      );
      this.replaceDocument(updated);
      await this.loadDocument(updated);
      this.message.set(`Filled ${names.length} form field${names.length === 1 ? '' : 's'}.${unsupportedNote}`);
    });
  }

  protected async createPdfFormFields(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    await this.run(async () => {
      const metadata = await this.api.getMetadata(this.baseUrl(), this.token(), doc.document_id);
      const countValue = await this.requestInput('Create PDF Form Fields', 'How many fields to add in this command? (1–10):', '1');
      if (countValue === null) return;
      const count = Number(countValue);
      if (!Number.isInteger(count) || count < 1 || count > 10) {
        this.error.set('Enter a field count from 1 to 10.');
        return;
      }
      const fields: Array<Record<string, unknown>> = [];
      for (let index = 0; index < count; index += 1) {
        const fieldTypeValue = await this.requestInput(
          `Form field ${index + 1} of ${count}`,
          'Type: text, checkbox, dropdown, or radio:',
          'text',
        );
        if (fieldTypeValue === null) return;
        const type = fieldTypeValue.trim().toLowerCase();
        if (!['text', 'checkbox', 'dropdown', 'radio'].includes(type)) {
          this.error.set('Choose text, checkbox, dropdown, or radio.');
          return;
        }
        const name = await this.requestInput('Form Field Name', 'Use a unique field name without periods:');
        if (name === null) return;
        if (!/^[^\u0000-\u001f.]{1,256}$/.test(name)) {
          this.error.set('Enter a unique field name up to 256 characters, without periods or control characters.');
          return;
        }
        const pageValue = await this.requestInput('Form Field Page', `Page number (1–${doc.page_count}):`, String(this.page()));
        if (pageValue === null) return;
        const page_number = Number(pageValue);
        if (!Number.isInteger(page_number) || page_number < 1 || page_number > doc.page_count) {
          this.error.set(`Enter a page number from 1 to ${doc.page_count}.`);
          return;
        }
        const pageInfo = metadata.pages[page_number - 1];
        const small = type === 'checkbox' || type === 'radio';
        const xValue = await this.requestInput('Form Field Position', `Horizontal position in PDF points (0–${Math.floor(pageInfo.width_points)}):`, '72');
        if (xValue === null) return;
        const yValue = await this.requestInput('Form Field Position', `Vertical position from the bottom-left in PDF points (0–${Math.floor(pageInfo.height_points)}):`, String(Math.max(0, Math.floor(pageInfo.height_points - 100))));
        if (yValue === null) return;
        const widthValue = await this.requestInput('Form Field Size', `Width in PDF points (maximum ${Math.floor(pageInfo.width_points)}):`, small ? '16' : '160');
        if (widthValue === null) return;
        const heightValue = await this.requestInput('Form Field Size', `Height in PDF points (maximum ${Math.floor(pageInfo.height_points)}):`, small ? '16' : '24');
        if (heightValue === null) return;
        const x = Number(xValue); const y = Number(yValue); const width = Number(widthValue); const height = Number(heightValue);
        if (![x, y, width, height].every(Number.isFinite) || x < 0 || y < 0 || width <= 0 || height <= 0 || x + width > pageInfo.width_points || y + height > pageInfo.height_points) {
          this.error.set('Enter a positive field size and a position that keeps the field within the selected page.');
          return;
        }
        const requiredValue = await this.requestInput('Required Field', 'Mark this field required? (yes or no):', 'no');
        if (requiredValue === null) return;
        if (!['yes', 'no'].includes(requiredValue.trim().toLowerCase())) {
          this.error.set('Enter yes or no for the required setting.');
          return;
        }
        const field: Record<string, unknown> = {
          type, name: name.trim(), page_number, x, y, width, height,
          required: requiredValue.trim().toLowerCase() === 'yes',
        };
        if (type === 'text') {
          const multilineValue = await this.requestInput('Text Field', 'Allow multiple lines? (yes or no):', 'no');
          if (multilineValue === null) return;
          if (!['yes', 'no'].includes(multilineValue.trim().toLowerCase())) {
            this.error.set('Enter yes or no for multiline text.');
            return;
          }
          field['multiline'] = multilineValue.trim().toLowerCase() === 'yes';
          const defaultValue = await this.requestInput('Text Field Default', 'Optional starting text:', '');
          if (defaultValue === null) return;
          if (defaultValue) field['default_value'] = defaultValue;
        } else if (type === 'checkbox') {
          const defaultValue = await this.requestInput('Checkbox Default', 'Check this box by default? (yes or no):', 'no');
          if (defaultValue === null) return;
          if (!['yes', 'no'].includes(defaultValue.trim().toLowerCase())) {
            this.error.set('Enter yes or no for the checkbox default.');
            return;
          }
          field['default_value'] = defaultValue.trim().toLowerCase() === 'yes';
        } else {
          const optionsValue = await this.requestInput('Form Field Choices', 'Enter comma-separated choice values:', 'Option 1, Option 2');
          if (optionsValue === null) return;
          const options = optionsValue.split(',').map((option) => option.trim()).filter(Boolean);
          if (!options.length || new Set(options).size !== options.length || options.some((option) => option.length > 128)) {
            this.error.set('Enter unique, non-empty choices up to 128 characters each.');
            return;
          }
          if (type === 'radio' && options.some((option) => !/^[A-Za-z0-9_-]{1,64}$/.test(option))) {
            this.error.set('Radio choice values may use only letters, numbers, hyphens, and underscores.');
            return;
          }
          field['options'] = options;
          const defaultValue = await this.requestInput('Form Field Default', `Optional default value (${options.join(', ')}):`, options[0]);
          if (defaultValue === null) return;
          if (defaultValue && !options.includes(defaultValue)) {
            this.error.set('Choose a default value from the listed choices.');
            return;
          }
          if (defaultValue) field['default_value'] = defaultValue;
        }
        fields.push(field);
      }
      if (!await this.confirm(`Create ${fields.length} form field${fields.length === 1 ? '' : 's'} on the selected pages? Fields are added as standard AcroForm widgets. Rotated/cropped pages, existing signatures, XFA, scripts and unsupported annotations are refused.`)) return;
      await this.mutate('pdf_form_create', { fields }, `Created ${fields.length} PDF form field${fields.length === 1 ? '' : 's'}.`);
    });
  }

  protected openCompressionDialog(): void {
    if (!this.selectedDocument()) return;
    this.compressQuality.set('medium');
    this.compressOptimizeImages.set(true);
    this.compressRemoveMetadata.set(false);
    this.editorDialog.set('compress');
  }

  protected async submitCompression(): Promise<void> {
    const quality = this.compressQuality();
    const optimize_images = this.compressOptimizeImages();
    const remove_metadata = this.compressRemoveMetadata();
    const details = [
      optimize_images ? `recompress embedded images using ${quality} JPEG quality` : 'leave embedded images unchanged',
      remove_metadata ? 'remove document Info and XMP metadata' : 'preserve document metadata',
    ].join(' and ');
    if (!await this.confirm(`Compress this PDF: ${details}? Image optimization may reduce visual quality. Unsupported structures and signed PDFs are refused; session undo will be available.`)) return;
    this.editorDialog.set(null);
    await this.mutate('pdf_compress', { quality, optimize_images, remove_metadata }, 'PDF compression complete. Review the image quality and metadata options used.');
  }

  protected async addWatermark(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const text = await this.requestInput('Add Watermark', 'Text to place over selected pages (Base-14 Helvetica, WinAnsi characters):', 'CONFIDENTIAL');
    if (!text?.trim()) return;
    const selection = await this.requestInput('Watermark Pages', `Pages to mark (1-${doc.page_count}; example: 1,3-5):`, `1-${doc.page_count}`);
    if (selection === null) return;
    const pageNumbers = this.parsePageSelection(selection, doc.page_count);
    if (!pageNumbers) {
      this.error.set(`Enter unique pages between 1 and ${doc.page_count}, such as 1,3-5.`);
      return;
    }
    const opacityValue = await this.requestInput('Watermark Opacity', 'Opacity from 0 to 1 (PDFCraft default is 0.3):', '0.3');
    if (opacityValue === null) return;
    const rotationValue = await this.requestInput('Watermark Rotation', 'Rotation in degrees (PDFCraft default is -45):', '-45');
    if (rotationValue === null) return;
    const sizeValue = await this.requestInput('Watermark Font Size', 'Font size in PDF points (1-200; PDFCraft default is 48):', '48');
    if (sizeValue === null) return;
    const colorValue = await this.requestInput('Watermark Color', 'Hex text color, for example #808080:', '#808080');
    if (colorValue === null) return;
    const opacity = Number(opacityValue); const rotation = Number(rotationValue); const font_size = Number(sizeValue);
    if (!Number.isFinite(opacity) || opacity < 0 || opacity > 1 || !Number.isFinite(rotation) || Math.abs(rotation) > 360 || !Number.isFinite(font_size) || font_size < 1 || font_size > 200) {
      this.error.set('Enter opacity 0–1, rotation -360–360°, and font size 1–200 points.');
      return;
    }
    if (!/^#[0-9a-fA-F]{6}$/.test(colorValue.trim())) {
      this.error.set('Enter a six-digit hex color such as #808080.');
      return;
    }
    const hex = colorValue.trim();
    const color = [Number.parseInt(hex.slice(1, 3), 16), Number.parseInt(hex.slice(3, 5), 16), Number.parseInt(hex.slice(5, 7), 16)].map((channel) => channel / 255);
    if (!await this.confirm(`Add “${text.trim()}” as a centered watermark to pages ${pageNumbers.join(', ')} at ${Math.round(opacity * 100)}% opacity? This text watermark can be removed only by editing page content.`)) return;
    await this.mutate('watermark_add', {
      page_numbers: pageNumbers,
      text: text.trim(), opacity, rotation, font_size, color,
    }, `Text watermark added to ${pageNumbers.length} page${pageNumbers.length === 1 ? '' : 's'}.`);
  }

  protected openImagePicker(): void {
    if (!this.selectedDocument()) {
      this.error.set('Open a PDF before adding an image.');
      return;
    }
    document.getElementById('image-file')?.click();
  }

  protected openImagesToPdfPicker(): void {
    if (!this.connected()) {
      this.error.set('Connect to the API before converting images.');
      return;
    }
    document.getElementById('image-pdf-files')?.click();
  }

  protected chooseImagesForPdf(event: Event): void {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    input.value = '';
    if (!files.length) return;
    const maxImageCount = this.hostedStudio ? 10 : 100;
    if (files.length > maxImageCount) {
      this.error.set(`Select no more than ${maxImageCount} images at once.`);
      return;
    }
    if (files.some((file) => {
      const extension = file.name.toLowerCase().split('.').pop();
      const supportedTypes = ['image/png', 'image/jpeg', 'image/webp', 'image/bmp', 'image/tiff'];
      const supportedExtensions = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff'];
      return file.type ? !supportedTypes.includes(file.type) : !supportedExtensions.includes(extension ?? '');
    })) {
      this.error.set('Choose PNG, JPEG, WebP, BMP, or TIFF images. SVG and HEIC are not supported yet.');
      return;
    }
    const maxImageBytes = this.hostedStudio ? 20 * 1024 * 1024 : 64 * 1024 * 1024;
    const maxBatchBytes = this.hostedStudio ? 20 * 1024 * 1024 : 256 * 1024 * 1024;
    if (files.some((file) => file.size > maxImageBytes) || files.reduce((sum, file) => sum + file.size, 0) > maxBatchBytes) {
      this.error.set(this.hostedStudio
        ? 'The hosted API limits the total image upload to 20 MiB.'
        : 'Each image must be 64 MiB or smaller and the combined upload must be no larger than 256 MiB.');
      return;
    }
    this.pendingImagePdfFiles.set(files);
    this.imagePdfPageSize.set('a4');
    this.imagePdfOrientation.set('auto');
    this.imagePdfMargin.set('36');
    this.imagePdfDpi.set('150');
    this.imagePdfScaleToFit.set(true);
    this.editorDialog.set('images-to-pdf');
  }

  protected setImagePdfPageSize(value: string): void {
    if (['fit', 'a3', 'a4', 'a5', 'letter', 'legal'].includes(value)) this.imagePdfPageSize.set(value as 'fit' | 'a3' | 'a4' | 'a5' | 'letter' | 'legal');
  }

  protected setImagePdfOrientation(value: string): void {
    if (value === 'auto' || value === 'portrait' || value === 'landscape') this.imagePdfOrientation.set(value);
  }

  protected async submitImagesToPdf(): Promise<void> {
    const files = this.pendingImagePdfFiles();
    if (!files?.length) return;
    const margin = Number(this.imagePdfMargin());
    const dpi = Number(this.imagePdfDpi());
    if (!Number.isFinite(margin) || margin < 0 || margin > 14400 || !Number.isInteger(dpi) || dpi < 36 || dpi > 600) {
      this.error.set('Enter a nonnegative margin and an integer resolution from 36 to 600 DPI.');
      return;
    }
    const size = this.imagePdfPageSize();
    const orientation = this.imagePdfOrientation();
    const destination = this.hostedStudio ? 'Render for processing' : 'the local API';
    if (!await this.confirm(`Create a ${size.toUpperCase()} PDF with ${files.length} image page${files.length === 1 ? '' : 's'}? The selected images will be sent to ${destination}.`)) return;
    this.editorDialog.set(null);
    await this.run(async () => {
      const doc = await this.api.createPdfFromImages(this.baseUrl(), this.token(), files, {
        dpi, page_size: size, orientation, margin, scale_to_fit: this.imagePdfScaleToFit(),
      });
      this.documents.update((items) => [...items, doc]);
      this.selectedId.set(doc.document_id);
      this.page.set(1);
      await this.loadDocument(doc);
      this.pendingImagePdfFiles.set(null);
      this.message.set(`Created a ${doc.page_count}-page PDF from ${files.length} images.`);
    });
  }

  protected async addImageFile(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    const doc = this.selectedDocument();
    if (!file || !doc) return;
    if (!['image/png', 'image/jpeg', 'image/webp', 'image/bmp', 'image/tiff'].includes(file.type)) {
      this.error.set('Choose a PNG, JPEG, WebP, BMP, or TIFF image.');
      return;
    }
    const maxImageBytes = this.hostedStudio ? 20 * 1024 * 1024 : 64 * 1024 * 1024;
    if (file.size > maxImageBytes) {
      this.error.set(this.hostedStudio ? 'Hosted API images are limited to 20 MiB.' : 'Image files must be 64 MiB or smaller.');
      return;
    }
    this.pendingImage.set(file);
    this.editorDialog.set('image');
  }

  protected async addImage(): Promise<void> {
    if (this.editorDialog() === 'transform-image') {
      const object = this.selectedImageObject();
      if (!object) return;
      const x = Number(this.imageX()); const y = Number(this.imageY()); const width = Number(this.imageWidth());
      const height = Number(this.imageHeight());
      if (![x, y, width, height].every(Number.isFinite) || x < 0 || y < 0 || width <= 0 || height <= 0) {
        this.error.set('Enter nonnegative coordinates and positive image dimensions.');
        return;
      }
      this.editorDialog.set(null);
      await this.mutate('image_transform_selected', {
        page_number: this.page(), object_handle: object.handle, x, y, width, height,
      }, 'Image updated.');
      this.selectedImageObject.set(null);
      return;
    }
    const file = this.pendingImage();
    const doc = this.selectedDocument();
    if (!file || !doc) return;
    const x = Number(this.imageX()); const y = Number(this.imageY()); const width = Number(this.imageWidth());
    const heightValue = this.imageHeight().trim();
    const height = heightValue ? Number(heightValue) : undefined;
    if (![x, y, width].every(Number.isFinite) || (height !== undefined && !Number.isFinite(height))) {
      this.error.set('Enter valid image coordinates and dimensions.');
      return;
    }
    if (x < 0 || y < 0 || width <= 0 || (height !== undefined && height <= 0)) {
      this.error.set('Image positions must be nonnegative and dimensions must be positive.');
      return;
    }
    if (this.hostedStudio && !await this.confirm('Upload this image to Render for processing?')) return;
    this.editorDialog.set(null);
    await this.run(async () => {
      const revision = await this.api.getRevision(this.baseUrl(), this.token(), doc.document_id);
      const updated = await this.api.uploadImageToPage(
        this.baseUrl(), this.token(), doc.document_id, this.page(), revision.revision,
        file, x, y, width, height,
      );
      this.replaceDocument(updated);
      await this.loadDocument(updated);
      this.pendingImage.set(null);
      this.message.set('Image added to the current page.');
    });
  }

  protected openShapeDialog(): void {
    if (!this.selectedDocument()) return;
    this.editorDialog.set('shape');
  }

  protected cancelEditorDialog(): void {
    this.editorDialog.set(null);
    this.pendingImage.set(null);
    this.selectedImageObject.set(null);
    this.selectedShapeObject.set(null);
    this.pendingImagePdfFiles.set(null);
  }

  protected async addShape(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const shape = this.shapeType();
    const x = Number(this.shapeX()); const y = Number(this.shapeY());
    const width = Number(this.shapeWidth()); const height = Number(this.shapeHeight());
    if (![x, y, width, height].every(Number.isFinite) || width <= 0 || height <= 0) {
      this.error.set('Enter valid shape coordinates and positive dimensions.');
      return;
    }
    if (x < 0 || y < 0) {
      this.error.set('Shape positions must be nonnegative.');
      return;
    }
    const isTransform = this.editorDialog() === 'transform-shape';
    const selected = this.selectedShapeObject();
    if (isTransform && !selected) return;
    if (!await this.confirm(`${isTransform ? 'Update' : 'Add'} a ${shape} ${isTransform ? 'on' : 'to'} page ${this.page()}?`)) return;
    this.editorDialog.set(null);
    if (isTransform) {
      await this.mutate('shape_transform', {
        page_number: this.page(), object_handle: selected!.handle, x, y, width, height,
      }, 'Shape updated.');
      this.selectedShapeObject.set(null);
      return;
    }
    await this.mutate('shape_add', {
      page_number: this.page(), shape, x, y, width, height,
      stroke_color: [0, 0, 0], fill_color: null, line_width: 1.5,
    }, `${shape} added.`);
  }

  protected transformShape(object: ApiPageObject): void {
    if (object.kind !== 'shape' || !object.bounds) return;
    this.selectedShapeObject.set(object);
    this.shapeX.set(String(object.bounds[0])); this.shapeY.set(String(object.bounds[1]));
    this.shapeWidth.set(String(object.bounds[2] - object.bounds[0]));
    this.shapeHeight.set(String(object.bounds[3] - object.bounds[1]));
    this.editorDialog.set('transform-shape');
  }

  protected async deleteShape(object: ApiPageObject): Promise<void> {
    if (object.kind !== 'shape' || !await this.confirm(`Delete the selected ${object.resource_name || 'shape'} from page ${this.page()}?`)) return;
    await this.mutate('shape_delete', { page_number: this.page(), object_handle: object.handle }, 'Shape deleted.');
  }

  protected openLinkDialog(): void {
    if (!this.selectedDocument()) return;
    this.linkUrl.set('https://');
    this.editorDialog.set('link');
  }

  protected async addLink(): Promise<void> {
    if (!this.selectedDocument()) return;
    const url = this.linkUrl().trim();
    if (!/^(https?:\/\/|mailto:)/i.test(url) || /[\u0000-\u001f]/.test(url)) {
      this.error.set('Enter a complete HTTP, HTTPS, or mailto link.');
      return;
    }
    const x = Number(this.shapeX()); const y = Number(this.shapeY());
    const width = Number(this.shapeWidth()); const height = Number(this.shapeHeight());
    if (![x, y, width, height].every(Number.isFinite) || x < 0 || y < 0 || width <= 0 || height <= 0) {
      this.error.set('Enter nonnegative positions and positive link dimensions.');
      return;
    }
    if (!await this.confirm(`Add a clickable link to ${url} on page ${this.page()}?`)) return;
    this.editorDialog.set(null);
    await this.mutate('link_add', { page_number: this.page(), url, x, y, width, height }, 'Link added to the current page.');
  }

  protected async history(action: 'undo' | 'redo'): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc || !await this.confirm(`${action === 'undo' ? 'Undo' : 'Redo'} the last document change?`)) return;
    await this.run(async () => {
      const current = await this.api.getRevision(this.baseUrl(), this.token(), doc.document_id);
      const updated = await this.api.applyHistory(this.baseUrl(), this.token(), doc.document_id, current.revision, action);
      this.replaceDocument(updated);
      await this.loadDocument(updated);
      this.message.set(`${action === 'undo' ? 'Undid' : 'Redid'} the last change.`);
    });
  }

  protected async mergeOpenDocuments(): Promise<void> {
    const open = this.documents();
    if (open.length < 2 || !await this.confirm(`Merge all ${open.length} open PDFs in tab order? The originals will remain open.`)) return;
    await this.run(async () => {
      const current: ApiDocumentSummary[] = [];
      for (const document of open) current.push(await this.api.getRevision(this.baseUrl(), this.token(), document.document_id));
      const merged = await this.api.mergeDocuments(this.baseUrl(), this.token(), current);
      this.documents.update((items) => [...items, merged]);
      this.selectedId.set(merged.document_id);
      this.page.set(1);
      await this.loadDocument(merged);
      this.message.set(`Merged ${open.length} PDFs into a new document; source tabs remain open.`);
    });
  }

  protected async extractPages(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const value = await this.requestInput('Extract pages', `Pages to extract from ${doc.page_count} pages (examples: 1,3-5):`, String(this.page()));
    if (!value?.trim()) return;
    const pageNumbers = this.parsePageSelection(value, doc.page_count);
    if (!pageNumbers) {
      this.error.set(`Enter unique page numbers between 1 and ${doc.page_count}, such as 1,3-5.`);
      return;
    }
    if (!await this.confirm(`Extract ${pageNumbers.length} page(s) to a new PDF?`)) return;
    await this.run(async () => {
      const current = await this.api.getRevision(this.baseUrl(), this.token(), doc.document_id);
      const extracted = await this.api.extractPages(this.baseUrl(), this.token(), doc.document_id, current.revision, pageNumbers);
      this.documents.update((items) => [...items, extracted]);
      this.selectedId.set(extracted.document_id);
      this.page.set(1);
      await this.loadDocument(extracted);
      this.message.set(`Extracted ${pageNumbers.length} page(s) into a new document.`);
    });
  }

  protected async splitPdf(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const value = await this.requestInput('Split PDF', `Split ${doc.page_count} pages into ranges, comma separated (example: 1-2,3-5):`, `1-${doc.page_count}`);
    if (!value?.trim()) return;
    const pageNumbers = this.parsePageSelection(value, doc.page_count);
    if (!pageNumbers) {
      this.error.set(`Enter unique page numbers between 1 and ${doc.page_count}, such as 1-2,3-5.`);
      return;
    }
    const ranges: Array<{ first_page: number; last_page: number }> = [];
    for (const part of value.split(',')) {
      const match = /^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$/.exec(part);
      if (!match) return;
      ranges.push({ first_page: Number(match[1]), last_page: Number(match[2] ?? match[1]) });
    }
    if (ranges.length > 7) {
      this.error.set('Split into at most 7 output PDFs per operation.');
      return;
    }
    if (!await this.confirm(`Create ${ranges.length} PDF file(s) from the selected ranges? The source stays open.`)) return;
    await this.run(async () => {
      const current = await this.api.getRevision(this.baseUrl(), this.token(), doc.document_id);
      const outputs = await this.api.splitDocument(this.baseUrl(), this.token(), doc.document_id, current.revision, ranges);
      this.documents.update((items) => [...items, ...outputs]);
      const latest = outputs.at(-1);
      if (latest) {
        this.selectedId.set(latest.document_id);
        this.page.set(1);
        await this.loadDocument(latest);
      }
      this.message.set(`Split into ${outputs.length} new PDF document(s); the source stays open.`);
    });
  }

  protected async searchText(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const query = await this.requestInput('Find text', 'Text to find in this PDF:');
    if (!query?.trim()) return;
    await this.run(async () => {
      const result = await this.api.searchText(this.baseUrl(), this.token(), doc.document_id, query.trim());
      if (!result.hits.length) {
        this.message.set(`No matches for “${query.trim()}”.`);
        return;
      }
      const summary = result.hits.map((hit) => `Page ${hit.page_number}: ${hit.snippet} (${hit.match_count})`).join(' · ');
      this.setPage(result.hits[0].page_number);
      this.message.set(`Found ${result.hits.length} matching page(s): ${summary}`);
    });
  }

  protected async exportText(): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const value = await this.requestInput('Export text', `Pages to export as text (1-${doc.page_count}; example: 1,3-5):`, `1-${doc.page_count}`);
    if (!value?.trim()) return;
    const pageNumbers = this.parsePageSelection(value, doc.page_count);
    if (!pageNumbers) {
      this.error.set(`Enter unique page numbers between 1 and ${doc.page_count}.`);
      return;
    }
    if (!await this.confirm(`Export text from ${pageNumbers.length} page(s)?`)) return;
    await this.run(async () => {
      const blob = await this.api.exportText(this.baseUrl(), this.token(), doc.document_id, pageNumbers);
      this.saveBlob(blob, 'technopdf-text.txt');
      this.message.set(`Exported text from ${pageNumbers.length} page(s).`);
    });
  }

  protected async exportImages(imageFormat: 'png' | 'jpeg' | 'webp' | 'bmp' | 'tiff' = 'png'): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    const labels = { png: 'PNG', jpeg: 'JPEG', webp: 'WebP', bmp: 'BMP', tiff: 'TIFF' };
    const label = labels[imageFormat];
    const value = await this.requestInput(`PDF to ${label}`, `Pages to export as ${label} (1-${doc.page_count}; maximum 100; example: 1,3-5):`, `1-${doc.page_count}`);
    if (!value?.trim()) return;
    const pageNumbers = this.parsePageSelection(value, doc.page_count);
    if (!pageNumbers) {
      this.error.set(`Enter unique page numbers between 1 and ${doc.page_count}.`);
      return;
    }
    if (pageNumbers.length > 100) {
      this.error.set('Export at most 100 pages at a time.');
      return;
    }
    const dpiValue = await this.requestInput(`PDF to ${label}`, 'Resolution in DPI (36-600):', '150');
    if (dpiValue === null) return;
    const dpi = Number(dpiValue);
    if (!Number.isInteger(dpi) || dpi < 36 || dpi > 600) {
      this.error.set('Enter an integer resolution from 36 to 600 DPI.');
      return;
    }
    let quality = 95;
    if (imageFormat === 'jpeg' || imageFormat === 'webp') {
      const qualityValue = await this.requestInput(`PDF to ${label}`, 'Image quality (1-100):', '92');
      if (qualityValue === null) return;
      quality = Number(qualityValue);
      if (!Number.isInteger(quality) || quality < 1 || quality > 100) {
        this.error.set('Enter an integer image quality from 1 to 100.');
        return;
      }
    }
    if (!await this.confirm(`Export ${pageNumbers.length} page(s) as ${dpi} DPI ${label} images?`)) return;
    await this.run(async () => {
      const blob = await this.api.exportImages(this.baseUrl(), this.token(), doc.document_id, pageNumbers, imageFormat, dpi, quality);
      this.saveBlob(blob, `technopdf-pages-${imageFormat}.zip`);
      this.message.set(`Exported ${pageNumbers.length} ${label} page image(s).`);
    });
  }

  protected async transformImage(object: ApiPageObject): Promise<void> {
    if (object.kind !== 'image' || !object.bounds) return;
    const [left, bottom, right, top] = object.bounds;
    this.selectedImageObject.set(object);
    this.imageX.set(String(Math.round(left)));
    this.imageY.set(String(Math.round(bottom)));
    this.imageWidth.set(String(Math.round(right - left)));
    this.imageHeight.set(String(Math.round(top - bottom)));
    this.editorDialog.set('transform-image');
  }

  protected async deleteImage(object: ApiPageObject): Promise<void> {
    if (object.kind !== 'image') return;
    if (!await this.confirm('Delete this image object from the current page?')) return;
    await this.mutate('image_delete_selected', {
      page_number: this.page(), object_handle: object.handle,
    }, 'Image deleted.');
  }

  protected async closeDocument(id: string): Promise<void> {
    const doc = this.documents().find((item) => item.document_id === id);
    if (!doc || !await this.confirm(`Close this ${doc.dirty ? 'unsaved ' : ''}document?`)) return;
    await this.run(async () => {
      const revision = await this.api.getRevision(this.baseUrl(), this.token(), id);
      await this.api.closeDocument(this.baseUrl(), this.token(), { ...doc, revision: revision.revision });
      this.documents.update((items) => items.filter((item) => item.document_id !== id));
      if (this.selectedId() === id) {
        const next = this.documents()[0] ?? null;
        this.selectedId.set(next?.document_id ?? null);
        this.pdfBlob.set(next ? await this.api.downloadPdf(this.baseUrl(), this.token(), next.document_id) : null);
      }
      this.message.set('Document closed.');
    });
  }

  protected reorder(event: CdkDragDrop<ApiDocumentSummary[]>): void {
    this.documents.update((items) => { const next = [...items]; moveItemInArray(next, event.previousIndex, event.currentIndex); return next; });
  }

  protected selectDocument(id: string): void {
    if (id === this.selectedId()) return;
    this.selectedId.set(id);
    this.pdfMetadata.set(null);
    this.setPage(1);
    const doc = this.documents().find((item) => item.document_id === id);
    if (doc) void this.run(async () => { await this.loadDocument(doc); this.message.set('Document loaded.'); });
  }
  protected selectWorkspace(id: string): void {
    this.workspace.set(id);
    const workspaceConfig: Record<string, { panel: 'properties' | 'pages' | 'objects' | 'convert' | 'secure'; filter: ToolboxFilter; label: string }> = {
      home: { panel: 'properties', filter: 'All', label: 'Home' },
      organize: { panel: 'pages', filter: 'Pages', label: 'Organize' },
      edit: { panel: 'objects', filter: 'Annotate', label: 'Edit' },
      convert: { panel: 'convert', filter: 'Export', label: 'Convert' },
      secure: { panel: 'secure', filter: 'Security', label: 'Secure' },
    };
    const config = workspaceConfig[id] ?? workspaceConfig['home'];
    const compactWindow = typeof window !== 'undefined' && window.matchMedia('(max-width: 780px)').matches;
    this.activePanel.set(compactWindow ? null : config.panel);
    if (compactWindow) this.toolboxCollapsed.set(true);
    this.toolboxFilter.set(config.filter);
    this.toolboxQuery.set('');
    this.message.set(`${config.label} workspace selected. Choose an action from the toolbar or Studio Toolbox.`);
  }
  protected selectToolboxFilter(filter: ToolboxFilter): void { this.toolboxFilter.set(filter); }
  protected toolboxToolCount(): number { return TOOLBOX_TOOLS.length; }
  protected toggleFavoriteTool(id: string): void {
    this.favoriteTools.update((ids) => ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]);
  }
  protected runTool(id: string): void {
    this.recentTools.update((ids) => [id, ...ids.filter((item) => item !== id)].slice(0, 12));
    if (typeof window !== 'undefined' && window.matchMedia('(max-width: 780px)').matches) {
      this.toolboxCollapsed.set(true);
    }
    if (id === 'open') this.openPicker();
    else if (id === 'create') void this.createBlank();
    else if (id === 'images-to-pdf') this.openImagesToPdfPicker();
    else if (id === 'merge') void this.mergeOpenDocuments();
    else if (id === 'insert') void this.runPageCommand('page_insert_blank');
    else if (id === 'duplicate') void this.runPageCommand('page_duplicate');
    else if (id === 'move-up') void this.runPageCommand('page_move', -1);
    else if (id === 'move-down') void this.runPageCommand('page_move', 1);
    else if (id === 'reverse-pages') void this.reversePages();
    else if (id === 'rotate-selected') void this.rotateSelectedPages();
    else if (id === 'rotate') void this.runPageCommand('page_rotate');
    else if (id === 'delete-page') void this.runPageCommand('page_delete');
    else if (id === 'remove-blank-pages') void this.removeBlankPages();
    else if (id === 'bookmark') void this.addBookmark();
    else if (id === 'remove-annotations') void this.removeAnnotations();
    else if (id === 'form-filler') void this.fillPdfForm();
    else if (id === 'form-creator') void this.createPdfFormFields();
    else if (id === 'extract') void this.extractPages();
    else if (id === 'split') void this.splitPdf();
    else if (id === 'divide-pages') void this.dividePages();
    else if (id === 'crop-pages') void this.cropPages();
    else if (id === 'view-metadata') void this.viewMetadata();
    else if (id === 'edit-metadata') void this.startMetadataEdit();
    else if (id === 'remove-metadata') void this.startMetadataRemoval();
    else if (id === 'add-text') void this.addText();
    else if (id === 'add-image') this.openImagePicker();
    else if (id === 'add-shape') this.openShapeDialog();
    else if (id === 'add-link') this.openLinkDialog();
    else if (id === 'add-sticky-note') void this.addStickyNote();
    else if (id === 'page-numbers') void this.addPageNumbers();
    else if (id === 'header-footer') void this.addHeaderFooter();
    else if (id === 'add-stamp') void this.addPresetStamp();
    else if (id === 'background-color') void this.addPageBackground();
    else if (id === 'invert-colors') void this.invertPageColors();
    else if (id === 'pdf-to-greyscale') void this.convertToGrayscale();
    else if (id === 'compress-pdf') this.openCompressionDialog();
    else if (id === 'add-watermark') void this.addWatermark();
    else if (id === 'search') void this.searchText();
    else if (id === 'export-text') void this.exportText();
    else if (id === 'export-png') void this.exportImages('png');
    else if (id === 'export-jpeg') void this.exportImages('jpeg');
    else if (id === 'export-webp') void this.exportImages('webp');
    else if (id === 'export-bmp') void this.exportImages('bmp');
    else if (id === 'export-tiff') void this.exportImages('tiff');
    else if (id === 'download') void this.download();
    else if (id === 'undo') void this.history('undo');
    else if (id === 'redo') void this.history('redo');
  }
  protected chooseCommand(command: string): void {
    this.commandQuery.set('');
    if (command === 'Create blank PDF') void this.createBlank();
    else if (command === 'Images to PDF') this.openImagesToPdfPicker();
    else if (command === 'Merge open PDFs') void this.mergeOpenDocuments();
    else if (command === 'Split PDF') void this.splitPdf();
    else if (command === 'Divide pages') void this.dividePages();
    else if (command === 'Crop PDF') void this.cropPages();
    else if (command === 'View Metadata') void this.viewMetadata();
    else if (command === 'Edit Metadata') void this.startMetadataEdit();
    else if (command === 'Remove Metadata') void this.startMetadataRemoval();
    else if (command === 'Extract pages') void this.extractPages();
    else if (command === 'Search text') void this.searchText();
    else if (command === 'Export text') void this.exportText();
    else if (command === 'Export pages as PNG') void this.exportImages('png');
    else if (command === 'Export pages as JPEG') void this.exportImages('jpeg');
    else if (command === 'Export pages as WebP') void this.exportImages('webp');
    else if (command === 'Export pages as BMP') void this.exportImages('bmp');
    else if (command === 'Export pages as TIFF') void this.exportImages('tiff');
    else if (command === 'Insert blank page') void this.runPageCommand('page_insert_blank');
    else if (command === 'Duplicate page') void this.runPageCommand('page_duplicate');
    else if (command === 'Rotate page') void this.runPageCommand('page_rotate');
    else if (command === 'Delete page') void this.runPageCommand('page_delete');
    else if (command === 'Remove Blank Pages') void this.removeBlankPages();
    else if (command === 'Add Bookmark') void this.addBookmark();
    else if (command === 'Remove Annotations') void this.removeAnnotations();
    else if (command === 'Reverse pages') void this.reversePages();
    else if (command === 'Rotate selected pages') void this.rotateSelectedPages();
    else if (command === 'Add text') void this.addText();
    else if (command === 'Add image') this.openImagePicker();
    else if (command === 'Add shape') this.openShapeDialog();
    else if (command === 'Add link') this.openLinkDialog();
    else if (command === 'Add sticky note') void this.addStickyNote();
    else if (command === 'Undo') void this.history('undo');
    else if (command === 'Redo') void this.history('redo');
    else if (command === 'Download current PDF') void this.download();
    else if (command === 'Close document' && this.selectedId()) void this.closeDocument(this.selectedId()!);
    else this.openPicker();
  }
  protected togglePanel(panel: 'properties' | 'pages' | 'objects'): void { this.activePanel.update((current) => current === panel ? null : panel); }
  protected setShapeType(value: string): void {
    if (value === 'rectangle' || value === 'ellipse' || value === 'line') this.shapeType.set(value);
  }
  protected setPage(pageNumber: number): void {
    if (pageNumber === this.page()) return;
    this.page.set(pageNumber);
    const doc = this.selectedDocument();
    if (doc) void this.refreshPageObjects(doc.document_id, pageNumber);
  }
  protected objectLabel(object: ApiPageObject): string {
    if (object.kind === 'text_run') return object.text?.replaceAll(/\s+/g, ' ').slice(0, 72) || 'Text';
    if (object.kind === 'link') return object.text || 'External link';
    return object.resource_name || object.kind;
  }
  protected pageCount(): number { return this.selectedDocument()?.page_count ?? 0; }
  protected setLayout(value: string): void {
    if (['single', 'continuous', 'two-up', 'two-up-continuous'].includes(value)) this.layout.set(value as PdfLayout);
  }
  protected zoomBy(delta: number): void { this.fitWidth.set(false); this.zoomScale.update((value) => Math.min(4, Math.max(0.25, Math.round((value + delta) * 100) / 100))); }
  protected zoomLabel(): string { return this.fitWidth() ? 'Fit width' : `${Math.round(this.zoomScale() * 100)}%`; }
  protected stepPage(direction: -1 | 1): void {
    const step = this.layout() === 'two-up' || this.layout() === 'two-up-continuous' ? 2 : 1;
    this.page.update((value) => Math.min(this.pageCount(), Math.max(1, value + direction * step)));
  }
  protected onViewerPageCount(count: number): void {
    if (count && this.selectedDocument() && count !== this.selectedDocument()!.page_count) {
      this.viewerError.set(`The PDF viewer found ${count} pages, but the local session reports ${this.selectedDocument()!.page_count}.`);
      return;
    }
    this.setPage(Math.min(Math.max(1, this.page()), count || 1));
  }
  protected onViewerError(message: string): void { this.viewerError.set(message); }
  protected pageNumbers(count: number): number[] { return Array.from({ length: Math.min(count, 100) }, (_, index) => index + 1); }
  protected toggleTheme(): void { this.dark.update((value) => !value); }
  protected toggleMenu(): void { this.menuOpen.update((value) => !value); }
  protected openPicker(): void {
    if (!this.connected()) {
      this.error.set('Connect to the API before opening a PDF.');
      return;
    }
    document.getElementById('pdf-file')?.click();
  }
  protected menuAction(action: 'open' | 'create' | 'download' | 'close'): void {
    this.menuOpen.set(false);
    if (action === 'open') this.openPicker();
    else if (action === 'create') void this.createBlank();
    else if (action === 'download') void this.download();
    else if (this.selectedId()) void this.closeDocument(this.selectedId()!);
  }

  private confirm(message: string): Promise<boolean> {
    this.confirmationMessage.set(message);
    return new Promise((resolve) => { this.confirmationResolver = resolve; });
  }
  private requestInput(title: string, message: string, defaultValue = ''): Promise<string | null> {
    this.promptTitle.set(title);
    this.promptMessage.set(message);
    this.promptValue.set(defaultValue);
    this.promptOpen.set(true);
    return new Promise((resolve) => { this.promptResolver = resolve; });
  }
  protected resolveInput(value: string | null): void {
    this.promptOpen.set(false);
    const resolve = this.promptResolver;
    this.promptResolver = null;
    resolve?.(value);
  }
  protected resolveConfirmation(approved: boolean): void {
    this.confirmationMessage.set(null);
    const resolve = this.confirmationResolver;
    this.confirmationResolver = null;
    resolve?.(approved);
  }
  private saveBlob(blob: Blob, filename: string): void {
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }
  private async loadDocument(doc: ApiDocumentSummary): Promise<void> {
    this.pdfBlob.set(await this.api.downloadPdf(this.baseUrl(), this.token(), doc.document_id));
    this.viewerError.set('');
    await this.refreshPageObjects(doc.document_id, this.page());
  }
  protected async refreshPageObjects(documentId: string, pageNumber: number): Promise<void> {
    try { this.pageObjects.set(await this.api.getPageObjects(this.baseUrl(), this.token(), documentId, pageNumber)); }
    catch { this.pageObjects.set([]); }
  }
  private async mutate(name: string, args: Record<string, unknown>, successMessage: string): Promise<void> {
    const doc = this.selectedDocument();
    if (!doc) return;
    await this.run(async () => {
      const current = await this.api.getRevision(this.baseUrl(), this.token(), doc.document_id);
      const updated = await this.api.executeCommand(this.baseUrl(), this.token(), doc.document_id, current.revision, name, args);
      this.replaceDocument(updated);
      await this.loadDocument(updated);
      this.message.set(successMessage);
    });
  }
  private replaceDocument(updated: ApiDocumentSummary): void {
    this.documents.update((items) => items.map((item) => item.document_id === updated.document_id ? updated : item));
  }
  private parsePageSelection(value: string, pageCount: number): number[] | null {
    const result: number[] = [];
    for (const part of value.split(',')) {
      const range = /^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$/.exec(part);
      if (!range) return null;
      const first = Number(range[1]);
      const last = Number(range[2] ?? range[1]);
      if (first < 1 || last < first || last > pageCount) return null;
      for (let pageNumber = first; pageNumber <= last; pageNumber += 1) result.push(pageNumber);
    }
    return result.length && new Set(result).size === result.length ? result : null;
  }
  private async run(action: () => Promise<void>): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true); this.error.set('');
    try { await action(); }
    catch (error) {
      const status = (error as { status?: number } | null)?.status;
      if (status === 0 || status === 401) {
        this.connected.set(false);
        this.documents.set([]);
        this.selectedId.set(null);
        this.pdfBlob.set(null);
        this.message.set(status === 401 ? 'API access token was rejected. Enter the current token and reconnect.' : 'API is unavailable. Check the API service and reconnect.');
      }
      this.error.set(apiErrorMessage(error));
    }
    finally { this.busy.set(false); }
  }
}

