export class ApiError extends Error {
  /** Keep the HTTP status alongside the API error message. */
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}


/** Send a request, read its JSON response, and report any API error. */
async function request(path, options = {}) {
  const response = await fetch(path, options);
  const contentType = response.headers.get("content-type") ?? "";
  const hasJson = contentType.includes("application/json");
  const body = hasJson ? await response.json() : null;

  if (!response.ok) {
    const detail = body?.detail;
    const message = typeof detail === "string"
      ? detail
      : `Request failed with status ${response.status}.`;

    throw new ApiError(message, response.status);
  }

  return body;
}


/** Check whether the API is responding. */
export function checkHealth() {
  return request("/api/health");
}


/** Create a batch to receive the selected photos. */
export function createBatch() {
  return request("/api/batches", {
    method: "POST",
  });
}


/** Send one group of files as multipart form data. */
export function uploadBatchImages(batchId, files) {
  const formData = new FormData();

  for (const file of files) {
    formData.append("files", file);
  }

  return request(`/api/batches/${batchId}/images`, {
    method: "POST",
    body: formData,
  });
}


/** Tell the API that the batch is ready for processing. */
export function completeBatch(batchId) {
  return request(`/api/batches/${batchId}/complete`, {
    method: "POST",
  });
}


/** Fetch the current status and progress of a batch. */
export function getBatch(batchId) {
  return request(`/api/batches/${batchId}`);
}


/** Fetch the seeded sample batch. */
export function getDemoBatch() {
  return request("/api/batches/demo");
}


/** Fetch the image summaries for a batch. */
export function getBatchImages(batchId) {
  return request(`/api/batches/${batchId}/images`);
}


/** Submit the user's search text for parsing and filtering. */
export function searchBatchImages(batchId, query, signal) {
  return request(`/api/batches/${batchId}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
    signal,
  });
}


/** Poll for matches using the already parsed criteria. */
export function getBatchSearchResults(batchId, result, signal) {
  const { batch_id, image_count, images, color_filter, color_analysis_pending, ...criteria } = result;
  return request(`/api/batches/${batchId}/search/results`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(criteria),
    signal,
  });
}


/** Ask the API to compare the selected photos in order. */
export function compareBatchImages(batchId, imageIds, question, signal) {
  return request(`/api/batches/${batchId}/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_ids: imageIds, question: question || undefined }),
    signal,
  });
}


/** Fetch one image with its detection boxes. */
export function getImageDetail(imageId) {
  return request(`/api/images/${imageId}`);
}
