import "./styles.css";

import {
  ApiError,
  checkHealth,
  compareBatchImages,
  completeBatch,
  createBatch,
  getBatch,
  getBatchImages,
  getBatchSearchResults,
  getDemoBatch,
  getImageDetail,
  searchBatchImages,
  uploadBatchImages,
} from "./api.js";
import { appendComparisonText, downloadComparisonReport } from "./comparison-report.js";


const MAX_FILES = 100;
const MAX_FILE_SIZE = 20 * 1024 * 1024;
const UPLOAD_CHUNK_SIZE = 10;
const STATUS_POLL_INTERVAL = 2000;
const ALLOWED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const TERMINAL_STATUSES = new Set(["completed", "partially_failed", "failed"]);
const RESULT_STATUSES = new Set(["completed", "partially_failed"]);
const COMPARISON_LABELS = ["Photo A", "Photo B", "Photo C"];

const elements = {
  apiStatusDot: document.querySelector("#api-status-dot"),
  apiStatusText: document.querySelector("#api-status-text"),
  batchId: document.querySelector("#batch-id"),
  batchSearchButton: document.querySelector("#batch-search-button"),
  batchSearchForm: document.querySelector("#batch-search-form"),
  batchSearchQuery: document.querySelector("#batch-search-query"),
  batchSearchReset: document.querySelector("#batch-search-reset"),
  batchStatus: document.querySelector("#batch-status"),
  clearButton: document.querySelector("#clear-button"),
  comparisonAnswer: document.querySelector("#comparison-answer"),
  comparisonButton: document.querySelector("#comparison-button"),
  comparisonColumn: document.querySelector("#comparison-column"),
  comparisonForm: document.querySelector("#comparison-form"),
  comparisonMessage: document.querySelector("#comparison-message"),
  comparisonPanel: document.querySelector("#comparison-panel"),
  comparisonPhotos: document.querySelector("#comparison-photos"),
  comparisonQuestion: document.querySelector("#comparison-question"),
  comparisonSelection: document.querySelector("#comparison-selection"),
  demoAttribution: document.querySelector("#demo-attribution"),
  demoButton: document.querySelector("#demo-button"),
  dropZone: document.querySelector("#drop-zone"),
  errorMessage: document.querySelector("#error-message"),
  failedImages: document.querySelector("#failed-images"),
  fileCount: document.querySelector("#file-count"),
  fileInput: document.querySelector("#file-input"),
  fileList: document.querySelector("#file-list"),
  newBatchButton: document.querySelector("#new-batch-button"),
  photoPreview: document.querySelector("#photo-preview"),
  photoPreviewContent: document.querySelector("#photo-preview-content"),
  photoPreviewDetectionsMessage: document.querySelector("#photo-preview-detections-message"),
  photoPreviewMessage: document.querySelector("#photo-preview-message"),
  photoPreviewTitle: document.querySelector("#photo-preview-title"),
  processedImages: document.querySelector("#processed-images"),
  progressBar: document.querySelector("#progress-bar"),
  progressLabel: document.querySelector("#progress-label"),
  progressTrack: document.querySelector("#progress-track"),
  progressValue: document.querySelector("#progress-value"),
  refreshButton: document.querySelector("#refresh-button"),
  resultsBody: document.querySelector("#results-body"),
  resultsMessage: document.querySelector("#results-message"),
  resultsPanel: document.querySelector("#results-panel"),
  resultsTable: document.querySelector("#results-table"),
  resultsTitle: document.querySelector("#results-title"),
  saveComparison: document.querySelector("#save-comparison"),
  stageCreated: document.querySelector("#stage-created"),
  stageQueued: document.querySelector("#stage-queued"),
  stageUploaded: document.querySelector("#stage-uploaded"),
  successMessage: document.querySelector("#success-message"),
  totalImages: document.querySelector("#total-images"),
  uploadButton: document.querySelector("#upload-button"),
  uploadProcessing: document.querySelector("#upload-processing"),
};

const state = {
  batch: null,
  busy: false,
  comparisonController: null,
  comparisonPhotos: [],
  comparisonResult: null,
  demoLoading: false,
  files: [],
  fileStatuses: new Map(),
  isDemoBatch: false,
  resultsBatchId: null,
  resultImages: [],
  searchController: null,
  statusPollTimer: null,
};


/** Identify a selected file by its name, size, and last modified time. */
function fileKey(file) {
  return `${file.name}:${file.size}:${file.lastModified}`;
}


/** Format a file size for display in the upload list. */
function formatBytes(bytes) {
  if (bytes < 1024) {
    return `${bytes} B`;
  }

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}


/** Split the selected files into groups for upload. */
function chunkFiles(files, size) {
  const chunks = [];

  for (let index = 0; index < files.length; index += size) {
    chunks.push(files.slice(index, index + size));
  }

  return chunks;
}


/** Display a status message with optional warning styling. */
function showMessage(element, message, { warning = false } = {}) {
  element.classList.toggle("results-message-warning", warning);
  element.textContent = message;
  element.hidden = false;
}


/** Hide the global success and error messages. */
function clearMessages() {
  elements.errorMessage.hidden = true;
  elements.successMessage.hidden = true;
}


/** Show the API error or a fallback message in the page. */
function showError(error) {
  const message = error instanceof ApiError
    ? `API error (${error.status}): ${error.message}`
    : error.message || "An unexpected error occurred.";

  showMessage(elements.errorMessage, message);
}


/** Update the upload bar, progress text, and accessible value. */
function setProgress(uploaded, total, label) {
  const percentage = total === 0 ? 0 : Math.round((uploaded / total) * 100);

  elements.progressBar.style.width = `${percentage}%`;
  elements.progressLabel.textContent = label;
  elements.progressValue.textContent = `${percentage}%`;
  elements.progressTrack.setAttribute("aria-valuenow", String(percentage));
}


/** Draw the selected file list and each file's upload status. */
function renderFiles() {
  elements.fileCount.textContent = `${state.files.length} / ${MAX_FILES}`;
  elements.fileList.replaceChildren();

  if (state.files.length === 0) {
    const emptyItem = document.createElement("li");
    emptyItem.className = "empty-state";
    emptyItem.textContent = "No images selected yet.";
    elements.fileList.append(emptyItem);
  }

  for (const file of state.files) {
    const status = state.fileStatuses.get(fileKey(file)) ?? "pending";
    const item = document.createElement("li");
    item.className = "file-item";

    const details = document.createElement("span");
    details.className = "file-details";

    const name = document.createElement("strong");
    name.textContent = file.name;

    const size = document.createElement("small");
    size.textContent = formatBytes(file.size);

    const statusElement = document.createElement("span");
    statusElement.className = `file-status file-status-${status}`;
    statusElement.textContent = status;

    details.append(name, size);
    item.append(details, statusElement);
    elements.fileList.append(item);
  }

  renderControls();
}


/** Display batch status, processing counts, and completed stages. */
function renderBatch() {
  const batch = state.batch;

  elements.batchId.textContent = batch?.id ?? "—";
  elements.batchStatus.textContent = batch?.status ?? "Not created";
  elements.totalImages.textContent = batch?.total_images ?? 0;
  elements.processedImages.textContent = batch?.processed_images ?? 0;
  elements.failedImages.textContent = batch?.failed_images ?? 0;
  elements.uploadProcessing.hidden = batch?.status !== "queued" && batch?.status !== "processing";
  elements.demoAttribution.hidden = !state.isDemoBatch;

  elements.stageCreated.classList.toggle("is-complete", Boolean(batch));
  elements.stageUploaded.classList.toggle(
    "is-complete",
    state.isDemoBatch || (state.files.length > 0 && uploadedFileCount() === state.files.length),
  );
  elements.stageQueued.classList.toggle(
    "is-complete",
    ["queued", "processing", "completed", "partially_failed"].includes(
      batch?.status,
    ),
  );

  renderControls();
}


/** Draw the image results and reset the comparison selection. */
function renderResults(images) {
  resetComparison();
  elements.resultsBody.replaceChildren();

  const canCompare = images.filter((image) => image.status === "completed").length >= 2;
  elements.comparisonColumn.hidden = !canCompare;
  elements.comparisonPanel.hidden = !canCompare;

  for (const image of images) {
    const row = elements.resultsBody.insertRow();
    if (canCompare) {
      const cell = row.insertCell();
      if (image.status === "completed") {
        const select = document.createElement("button");
        select.type = "button";
        select.className = "comparison-select";
        select.dataset.comparisonId = image.id;
        select.dataset.filename = image.original_filename;
        select.addEventListener("click", () => toggleComparisonPhoto(image));
        cell.append(select);
      }
    }

    const filename = document.createElement("th");
    filename.scope = "row";

    const previewButton = document.createElement("button");
    previewButton.type = "button";
    previewButton.className = "image-preview-button";
    previewButton.textContent = image.original_filename;
    previewButton.setAttribute("aria-haspopup", "dialog");
    previewButton.addEventListener("click", () => openPhotoPreview(image));

    filename.append(previewButton);
    row.append(filename);

    row.insertCell().textContent = image.status;
    row.insertCell().textContent = image.detected_apple_count ?? "—";
  }

  elements.resultsTable.hidden = images.length === 0;
  renderComparisonSelection();
}


/** Cancel any running comparison and clear the answer and save controls. */
function clearComparisonAnswer() {
  state.comparisonController?.abort();
  state.comparisonController = null;
  state.comparisonResult = null;
  elements.saveComparison.hidden = true;
  elements.comparisonMessage.hidden = true;
  elements.comparisonAnswer.hidden = true;
  elements.comparisonAnswer.replaceChildren();
  setComparisonPending(false);
}


/** Clear the comparison selection, form, and previews. */
function resetComparison() {
  state.comparisonPhotos = [];
  clearComparisonAnswer();
  elements.comparisonForm.reset();
  elements.comparisonForm.hidden = true;
  elements.comparisonPanel.hidden = true;
  elements.comparisonPhotos.replaceChildren();
}


/** Add or remove a result photo from the comparison selection. */
function toggleComparisonPhoto(image) {
  const selected = state.comparisonPhotos;
  const index = selected.findIndex((photo) => photo.id === image.id);

  if (index >= 0) {
    selected.splice(index, 1);
  } else if (selected.length < COMPARISON_LABELS.length) {
    selected.push(image);
  } else {
    return;
  }

  clearComparisonAnswer();
  renderComparisonSelection();
}


/** Update selection buttons and preview the labeled photos. */
function renderComparisonSelection() {
  const selected = state.comparisonPhotos;

  for (const button of elements.resultsBody.querySelectorAll(".comparison-select")) {
    const index = selected.findIndex((photo) => photo.id === button.dataset.comparisonId);
    const isSelected = index >= 0;
    const label = isSelected ? COMPARISON_LABELS[index] : "Select";
    button.textContent = label;
    button.setAttribute("aria-label", `${label} · ${button.dataset.filename}`);
    button.setAttribute("aria-pressed", String(isSelected));
    button.disabled = !isSelected && selected.length >= COMPARISON_LABELS.length;
  }

  elements.comparisonSelection.textContent = selected.length === 0
    ? "Select two or three photos from the results below."
    : `${selected.length} of ${COMPARISON_LABELS.length} selected${selected.length === 1 ? " · Pick at least one more photo" : ""}.`;
  elements.comparisonPhotos.replaceChildren();

  for (const [index, image] of selected.entries()) {
    const figure = document.createElement("figure");
    const photo = document.createElement("img");
    photo.src = image.content_url;
    photo.alt = image.original_filename;

    const caption = document.createElement("figcaption");
    const label = document.createElement("strong");
    label.textContent = COMPARISON_LABELS[index];
    const filename = document.createElement("span");
    filename.textContent = image.original_filename;
    const count = document.createElement("small");
    count.textContent = `Predicted apples · ${image.detected_apple_count ?? "—"}`;

    caption.append(label, filename, count);
    figure.append(photo, caption);
    elements.comparisonPhotos.append(figure);
  }

  elements.comparisonForm.hidden = selected.length < 2;
  setComparisonPending(Boolean(state.comparisonController));
}


/** Update the form controls while a vision comparison is running. */
function setComparisonPending(pending) {
  const count = state.comparisonPhotos.length;
  elements.comparisonButton.disabled = pending || count < 2;
  elements.comparisonButton.textContent = pending ? "Comparing…" : `Compare (${count})`;
  elements.comparisonQuestion.disabled = pending;
}


/** Download the current report and show whether the download started. */
async function saveComparison() {
  const result = state.comparisonResult;
  const button = elements.saveComparison;
  if (!result || button.disabled) {
    return;
  }

  button.disabled = true;
  showMessage(elements.comparisonMessage, "Preparing your comparison report…");
  try {
    await downloadComparisonReport(result);
    if (state.comparisonResult === result) {
      showMessage(elements.comparisonMessage, "Comparison report download started.");
    }
  } catch (error) {
    if (state.comparisonResult === result) {
      showMessage(elements.comparisonMessage, `Could not save the comparison. ${error.message}`, { warning: true });
    }
  } finally {
    if (state.comparisonResult === result) {
      button.disabled = false;
    }
  }
}


/** Send the selected photo IDs and question, then display the vision answer. */
async function runComparison(event) {
  event.preventDefault();
  const batchId = state.resultsBatchId;
  const photos = state.comparisonPhotos.map((photo, index) => ({
    ...photo,
    label: COMPARISON_LABELS[index],
  }));
  const imageIds = photos.map((photo) => photo.id);
  if (!batchId || imageIds.length < 2 || state.comparisonController) {
    return;
  }

  const question = elements.comparisonQuestion.value.trim();
  clearComparisonAnswer();
  const controller = new AbortController();
  state.comparisonController = controller;
  setComparisonPending(true);
  showMessage(elements.comparisonMessage, "Comparing photos…");

  try {
    const { comparison } = await compareBatchImages(batchId, imageIds, question, controller.signal);
    if (state.comparisonController === controller) {
      elements.comparisonMessage.hidden = true;
      state.comparisonResult = { comparison, question, photos };
      appendComparisonText(elements.comparisonAnswer, comparison);
      elements.comparisonAnswer.hidden = false;
      elements.saveComparison.disabled = false;
      elements.saveComparison.hidden = false;
    }
  } catch (error) {
    if (state.comparisonController === controller) {
      const detail = error instanceof ApiError ? error.message : "Please try again.";
      showMessage(elements.comparisonMessage, `Could not compare the photos. ${detail}`);
    }
  } finally {
    if (state.comparisonController === controller) {
      state.comparisonController = null;
      setComparisonPending(false);
    }
  }
}


/** Show the unfiltered images for the current batch. */
function showAllBatchImages() {
  renderResults(state.resultImages);
  if (state.resultImages.length === 0) {
    showMessage(elements.resultsMessage, "This batch has no images.");
  } else {
    elements.resultsMessage.hidden = true;
  }
}


/** Enable or disable the search controls during a request. */
function setBatchSearchPending(pending) {
  elements.batchSearchButton.disabled = pending;
  elements.batchSearchQuery.disabled = pending;
}


/** Cancel the active search and clear its input. */
function resetBatchSearch() {
  state.searchController?.abort();
  state.searchController = null;
  setBatchSearchPending(false);
  elements.batchSearchForm.reset();
}


/** Turn count comparisons into a phrase for the results message. */
function describeAppleCountFilter(result) {
  if (Number.isInteger(result.apple_count_gte) && Number.isInteger(result.apple_count_lte)) {
    return `${result.apple_count_gte}–${result.apple_count_lte}`;
  }

  const conditions = [
    [result.apple_count_gt, "more than"],
    [result.apple_count_gte, "at least"],
    [result.apple_count_lt, "fewer than"],
    [result.apple_count_lte, "at most"],
    [result.apple_count_eq, "exactly"],
    [result.apple_count_ne, "a count other than"],
  ];

  return conditions
    .filter(([count]) => Number.isInteger(count))
    .map(([count, phrase]) => `${phrase} ${count}`)
    .join(" and ");
}


/** Submit a search, wait for any color jobs, and render the matching images. */
async function runBatchSearch(event) {
  event.preventDefault();
  const batchId = state.resultsBatchId;
  if (!batchId || state.searchController) {
    return;
  }

  const query = elements.batchSearchQuery.value.trim();
  const message = elements.resultsMessage;
  if (!query) {
    showMessage(message, "Enter a search query.");
    return;
  }

  const controller = new AbortController();
  state.searchController = controller;
  setBatchSearchPending(true);
  showMessage(message, "Searching…");

  try {
    let result = await searchBatchImages(batchId, query, controller.signal);
    if (result.color_analysis_pending && !controller.signal.aborted) {
      showMessage(message, "Analyzing apple colors…");
    }
    while (result.color_analysis_pending && !controller.signal.aborted) {
      await new Promise((resolve) => window.setTimeout(resolve, STATUS_POLL_INTERVAL));
      if (controller.signal.aborted) {
        return;
      }
      result = await getBatchSearchResults(batchId, result, controller.signal);
    }
    if (controller.signal.aborted) {
      return;
    }

    if (result.image_count === null) {
      const unsupported = result.unsupported_constraints;
      const explanation = unsupported.length > 0
        ? `This search includes unsupported conditions (${unsupported.join(", ")}).`
        : "This search couldn’t be applied.";
      showMessage(
        message,
        `${explanation} Try a count or color filter, such as “Show photos with more than 30 apples.”`,
        { warning: true },
      );
      return;
    }

    renderResults(result.images);
    const countDescription = describeAppleCountFilter(result);
    const hasColorFilters = Boolean(result.color_filters?.length);
    const description = hasColorFilters
      ? "matching your search"
      : `with ${countDescription} detected apples`;
    const noMatches = hasColorFilters
      ? "No photos match your search."
      : `No photos have ${countDescription} detected apples.`;
    const summary = result.image_count === 0
      ? noMatches
      : `Showing ${result.image_count} of ${state.resultImages.length} photos ${description}.`;
    showMessage(message, summary);
  } catch (error) {
    if (!controller.signal.aborted) {
      const detail = error instanceof ApiError ? ` ${error.message}` : " Please try again.";
      showMessage(message, `Could not complete the search.${detail}`);
    }
  } finally {
    if (state.searchController === controller) {
      state.searchController = null;
      setBatchSearchPending(false);
    }
  }
}


/** Build an SVG overlay from the normalized detection boxes. */
function createDetectionOverlay(detections) {
  const svgNamespace = "http://www.w3.org/2000/svg";
  const overlay = document.createElementNS(svgNamespace, "svg");
  overlay.classList.add("photo-preview-overlay");
  overlay.setAttribute("viewBox", "0 0 1 1");
  overlay.setAttribute("preserveAspectRatio", "none");
  overlay.setAttribute("aria-hidden", "true");

  for (const detection of detections) {
    const box = document.createElementNS(svgNamespace, "rect");
    box.setAttribute("x", detection.x_min);
    box.setAttribute("y", detection.y_min);
    box.setAttribute("width", detection.x_max - detection.x_min);
    box.setAttribute("height", detection.y_max - detection.y_min);
    overlay.append(box);
  }

  return overlay;
}


/** Check whether an async response still belongs to the open preview. */
function isCurrentPhotoPreview(frame) {
  return elements.photoPreview.open && frame.parentNode === elements.photoPreviewContent;
}


/** Fetch and draw boxes only if the requested photo is still open. */
async function loadPhotoDetections(imageId, frame) {
  const message = elements.photoPreviewDetectionsMessage;

  try {
    const { detections, status } = await getImageDetail(imageId);
    if (!isCurrentPhotoPreview(frame)) {
      return;
    }

    if (detections.length > 0) {
      frame.append(createDetectionOverlay(detections));
    } else {
      showMessage(message, status === "completed" ? "No apples detected." : "No detections available.");
    }
  } catch {
    if (isCurrentPhotoPreview(frame)) {
      showMessage(message, "Could not load detection boxes.");
    }
  }
}


/** Open the photo dialog and start loading the image and its detections. */
function openPhotoPreview(image) {
  const dialog = elements.photoPreview;
  const content = elements.photoPreviewContent;
  const message = elements.photoPreviewMessage;
  elements.photoPreviewTitle.textContent = image.original_filename;
  elements.photoPreviewDetectionsMessage.hidden = true;
  showMessage(message, "Loading photo…");

  const frame = document.createElement("div");
  frame.className = "photo-preview-frame";
  frame.hidden = true;

  const photo = document.createElement("img");
  photo.className = "photo-preview-image";
  photo.alt = image.original_filename;
  photo.addEventListener("load", () => {
    if (isCurrentPhotoPreview(frame)) {
      frame.style.setProperty("--photo-width", `${photo.naturalWidth}px`);
      frame.style.setProperty("--photo-aspect-ratio", photo.naturalWidth / photo.naturalHeight);
      frame.hidden = false;
      message.hidden = true;
    }
  }, { once: true });
  photo.addEventListener("error", () => {
    if (isCurrentPhotoPreview(frame)) {
      showMessage(message, "Could not load this photo.");
    }
  }, { once: true });

  frame.append(photo);
  content.replaceChildren(frame);
  dialog.showModal();
  photo.src = image.content_url;
  loadPhotoDetections(image.id, frame);
}


/** Fetch and display the images when batch processing has finished. */
async function loadBatchResults() {
  const batch = state.batch;
  if (!batch || !RESULT_STATUSES.has(batch.status) || state.resultsBatchId === batch.id) {
    return;
  }

  const batchId = batch.id;
  state.resultsBatchId = batchId;
  elements.resultsPanel.hidden = false;
  showMessage(elements.resultsMessage, "Loading results…");

  try {
    const { images } = await getBatchImages(batchId);
    if (state.resultsBatchId === batchId) {
      state.resultImages = images;
      elements.batchSearchForm.hidden = images.length === 0;
      showAllBatchImages();
    }
  } catch {
    if (state.resultsBatchId === batchId) {
      state.resultsBatchId = null;
      showMessage(elements.resultsMessage, "Could not load results. Use Refresh status to try again.");
    }
  }
}


/** Update the available upload, demo, and batch actions from the current state. */
function renderControls() {
  const hasFiles = state.files.length > 0;
  const uploadFinished = hasFiles && uploadedFileCount() === state.files.length;
  const acceptsUploads = !state.batch || state.batch.status === "uploading";

  elements.uploadButton.disabled = state.busy || !hasFiles || !acceptsUploads;
  elements.clearButton.disabled = state.busy || Boolean(state.batch);
  elements.fileInput.disabled = state.busy || Boolean(state.batch);
  elements.refreshButton.disabled = state.busy || !state.batch;
  elements.newBatchButton.disabled = state.demoLoading;
  elements.demoButton.hidden = hasFiles || Boolean(state.batch);
  elements.demoButton.disabled = state.busy;
  elements.demoButton.textContent = state.demoLoading ? "Opening sample photos…" : "Try sample photos";

  if (state.busy) {
    elements.uploadButton.textContent = "Working…";
  } else if (state.batch && !uploadFinished) {
    elements.uploadButton.textContent = "Retry remaining uploads";
  } else {
    elements.uploadButton.textContent = "Create batch and upload";
  }
}


/** Count the selected files whose uploads have succeeded. */
function uploadedFileCount() {
  return state.files.filter(
    (file) => state.fileStatuses.get(fileKey(file)) === "uploaded",
  ).length;
}


/** Validate newly selected files and add them to the upload list. */
function addFiles(fileList) {
  if (state.demoLoading) {
    return;
  }

  clearMessages();

  if (state.batch) {
    showMessage(
      elements.errorMessage,
      "Start a new batch before selecting a different set of files.",
    );
    return;
  }

  const currentKeys = new Set(state.files.map(fileKey));
  const accepted = [];
  const rejected = [];

  for (const file of fileList) {
    if (!ALLOWED_TYPES.has(file.type)) {
      rejected.push(`${file.name}: only JPEG, PNG, and WebP are accepted`);
      continue;
    }

    if (file.size > MAX_FILE_SIZE) {
      rejected.push(`${file.name}: larger than 20 MB`);
      continue;
    }

    if (currentKeys.has(fileKey(file))) {
      continue;
    }

    if (state.files.length + accepted.length >= MAX_FILES) {
      rejected.push(`${file.name}: batch limit reached`);
      continue;
    }

    accepted.push(file);
    currentKeys.add(fileKey(file));
  }

  for (const file of accepted) {
    state.fileStatuses.set(fileKey(file), "pending");
  }

  state.files.push(...accepted);
  renderFiles();

  if (rejected.length > 0) {
    showMessage(elements.errorMessage, "Please provide no more than 100 images!");
  }
}


/** Cancel current work in the browser and reset the controls for a new batch. */
function resetWorkspace() {
  stopStatusPolling();
  resetBatchSearch();
  resetComparison();
  if (elements.photoPreview.open) {
    elements.photoPreview.close();
  }

  state.batch = null;
  state.isDemoBatch = false;
  state.busy = false;
  state.files = [];
  state.fileStatuses.clear();
  state.resultsBatchId = null;
  state.resultImages = [];
  elements.fileInput.value = "";
  elements.resultsBody.replaceChildren();
  elements.batchSearchForm.hidden = true;
  elements.resultsPanel.hidden = true;
  elements.resultsTable.hidden = true;

  clearMessages();
  setProgress(0, 0, "Waiting for files");
  renderFiles();
  renderBatch();
}


/** Open the sample batch and load its processed photos. */
async function openDemoBatch() {
  if (state.busy || state.batch || state.files.length > 0) {
    return;
  }

  state.busy = true;
  state.demoLoading = true;
  clearMessages();
  renderControls();

  try {
    state.batch = await getDemoBatch();
    state.isDemoBatch = true;
    setProgress(state.batch.total_images, state.batch.total_images, "Sample photos ready");
    renderBatch();
    await loadBatchResults();
    elements.resultsTitle.focus();
  } catch (error) {
    showError(error);
  } finally {
    state.busy = false;
    state.demoLoading = false;
    renderControls();
  }
}


/** Create a batch, upload files in groups, then queue processing and start polling. */
async function runUploadFlow() {
  if (state.busy || state.files.length === 0) {
    return;
  }

  state.busy = true;
  clearMessages();
  renderControls();

  try {
    if (!state.batch) {
      setProgress(0, state.files.length, "Creating batch");
      state.batch = await createBatch();
      renderBatch();
    }

    const pendingFiles = state.files.filter(
      (file) => state.fileStatuses.get(fileKey(file)) !== "uploaded",
    );

    for (const chunk of chunkFiles(pendingFiles, UPLOAD_CHUNK_SIZE)) {
      for (const file of chunk) {
        state.fileStatuses.set(fileKey(file), "uploading");
      }
      renderFiles();

      await uploadBatchImages(state.batch.id, chunk);

      for (const file of chunk) {
        state.fileStatuses.set(fileKey(file), "uploaded");
      }

      const uploaded = uploadedFileCount();
      setProgress(uploaded, state.files.length, `Uploaded ${uploaded} of ${state.files.length}`);
      renderFiles();
      renderBatch();
    }

    setProgress(state.files.length, state.files.length, "Finalizing batch");
    state.batch = await completeBatch(state.batch.id);
    renderBatch();
    setProgress(state.files.length, state.files.length, "Upload complete");

    showMessage(
      elements.successMessage,
      "The originals were stored. Worker progress will refresh automatically.",
    );
    startStatusPolling();
    loadBatchResults();
  } catch (error) {
    for (const file of state.files) {
      if (state.fileStatuses.get(fileKey(file)) === "uploading") {
        state.fileStatuses.set(fileKey(file), "error");
      }
    }

    renderFiles();
    showError(error);
  } finally {
    state.busy = false;
    renderControls();
  }
}


/** Fetch and display the latest status of the current batch on demand. */
async function refreshBatchStatus() {
  if (!state.batch || state.busy) {
    return;
  }

  state.busy = true;
  clearMessages();
  renderControls();

  const batchId = state.batch.id;
  try {
    const batch = await getBatch(batchId);
    if (state.batch?.id !== batchId) {
      return;
    }

    state.batch = batch;
    renderBatch();
    if (TERMINAL_STATUSES.has(batch.status)) {
      stopStatusPolling();
      loadBatchResults();
    }
    showMessage(
      elements.successMessage,
      `Batch status refreshed: ${state.batch.status}.`,
    );
  } catch (error) {
    showError(error);
  } finally {
    state.busy = false;
    renderControls();
  }
}


/** Clear the timer used to check batch status. */
function stopStatusPolling() {
  if (state.statusPollTimer !== null) {
    window.clearInterval(state.statusPollTimer);
    state.statusPollTimer = null;
  }
}


/** Check batch progress regularly until processing finishes or the request fails. */
function startStatusPolling() {
  stopStatusPolling();

  if (!state.batch || TERMINAL_STATUSES.has(state.batch.status)) {
    return;
  }

  let pollInProgress = false;
  const timer = window.setInterval(async () => {
    if (!state.batch || state.busy || pollInProgress) {
      return;
    }

    pollInProgress = true;
    try {
      const batch = await getBatch(state.batch.id);
      if (state.statusPollTimer !== timer) {
        return;
      }

      state.batch = batch;
      renderBatch();

      if (TERMINAL_STATUSES.has(state.batch.status)) {
        stopStatusPolling();
        loadBatchResults();
        showMessage(
          elements.successMessage,
          `Batch processing finished with status: ${state.batch.status}.`,
        );
      }
    } catch (error) {
      if (state.statusPollTimer === timer) {
        stopStatusPolling();
        showError(error);
      }
    } finally {
      pollInProgress = false;
    }
  }, STATUS_POLL_INTERVAL);
  state.statusPollTimer = timer;
}


/** Refresh the API connectivity indicator on the page. */
async function updateApiStatus() {
  try {
    await checkHealth();
    elements.apiStatusDot.classList.add("is-online");
    elements.apiStatusText.textContent = "API connected";
  } catch {
    elements.apiStatusDot.classList.remove("is-online");
    elements.apiStatusText.textContent = "API unavailable";
  }
}


elements.fileInput.addEventListener("change", (event) => {
  addFiles(Array.from(event.target.files));
});

elements.dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  elements.dropZone.classList.add("is-dragging");
});

elements.dropZone.addEventListener("dragleave", () => {
  elements.dropZone.classList.remove("is-dragging");
});

elements.dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  elements.dropZone.classList.remove("is-dragging");
  addFiles(Array.from(event.dataTransfer.files));
});

elements.clearButton.addEventListener("click", resetWorkspace);
elements.newBatchButton.addEventListener("click", resetWorkspace);
elements.uploadButton.addEventListener("click", runUploadFlow);
elements.demoButton.addEventListener("click", openDemoBatch);
elements.refreshButton.addEventListener("click", () => refreshBatchStatus());
elements.batchSearchForm.addEventListener("submit", runBatchSearch);
elements.comparisonForm.addEventListener("submit", runComparison);
elements.saveComparison.addEventListener("click", saveComparison);
elements.batchSearchReset.addEventListener("click", () => {
  resetBatchSearch();
  showAllBatchImages();
});
elements.photoPreview.addEventListener("close", () => {
  if (!elements.photoPreview.open) {
    elements.photoPreviewContent.replaceChildren();
  }
});

resetWorkspace();
updateApiStatus();
