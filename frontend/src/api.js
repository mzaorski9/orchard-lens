export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}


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


export function checkHealth() {
  return request("/api/health");
}


export function createBatch() {
  return request("/api/batches", {
    method: "POST",
  });
}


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


export function completeBatch(batchId) {
  return request(`/api/batches/${batchId}/complete`, {
    method: "POST",
  });
}


export function getBatch(batchId) {
  return request(`/api/batches/${batchId}`);
}


export function getDemoBatch() {
  return request("/api/batches/demo");
}


export function getBatchImages(batchId) {
  return request(`/api/batches/${batchId}/images`);
}


export function searchBatchImages(batchId, query, signal) {
  return request(`/api/batches/${batchId}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
    signal,
  });
}


export function getBatchSearchResults(batchId, result, signal) {
  const { batch_id, image_count, images, color_filter, color_analysis_pending, ...criteria } = result;
  return request(`/api/batches/${batchId}/search/results`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(criteria),
    signal,
  });
}


export function compareBatchImages(batchId, imageIds, question, signal) {
  return request(`/api/batches/${batchId}/compare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_ids: imageIds, question: question || undefined }),
    signal,
  });
}


export function getImageDetail(imageId) {
  return request(`/api/images/${imageId}`);
}
