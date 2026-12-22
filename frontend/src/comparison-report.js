/** Render model text with bold spans and list bullets while treating HTML as text. */
export function appendComparisonText(container, comparison) {
  const text = comparison.replace(/^[ \t]*[-*][ \t]+/gm, "• ");

  // Treat the model output as text, with basic support for Markdown bold.
  for (const [index, part] of text.split(/\*\*([^*\n]+)\*\*/g).entries()) {
    if (index % 2 === 0) {
      container.append(part);
    } else {
      const strong = container.ownerDocument.createElement("strong");
      strong.textContent = part;
      container.append(strong);
    }
  }
}


/** Fetch the original photo and convert it to a data URL for offline use. */
async function loadEmbeddedPhoto(photo) {
  const response = await fetch(photo.content_url);
  if (!response.ok) {
    throw new Error(`Could not load ${photo.label}.`);
  }

  const image = await response.blob();
  if (!image.size || !["image/jpeg", "image/png", "image/webp"].includes(image.type)) {
    throw new Error(`Could not read ${photo.label} as an image.`);
  }

  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error(`Could not embed ${photo.label}.`));
    reader.readAsDataURL(image);
  });
}


/** Download the comparison and its original photos in a standalone HTML file. */
export async function downloadComparisonReport({ comparison, question, photos }) {
  const embeddedPhotos = await Promise.all(photos.map(loadEmbeddedPhoto));
  const report = document.implementation.createHTMLDocument("Orchard Lens comparison");
  report.documentElement.lang = "en";
  const charset = report.createElement("meta");
  charset.setAttribute("charset", "utf-8");
  report.head.prepend(charset);
  const viewport = report.createElement("meta");
  viewport.name = "viewport";
  viewport.content = "width=device-width, initial-scale=1";
  const style = report.createElement("style");
  style.textContent = `
    body { margin: 2rem auto; padding: 0 1rem; max-width: 64rem; color: #23332a;
           font: 1rem/1.6 system-ui, sans-serif; }
    .photos { display: grid; gap: 1rem;
              grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); }
    figure { margin: 0; overflow-wrap: anywhere; break-inside: avoid; }
    img { width: 100%; aspect-ratio: 4 / 3; object-fit: contain; background: #edf1ea; }
    figcaption > * { display: block; }
    .answer { white-space: pre-wrap; overflow-wrap: anywhere; }
  `;
  report.head.append(viewport, style);

  const heading = report.createElement("h1");
  heading.textContent = "Orchard Lens comparison";
  report.body.append(heading);
  if (question) {
    const prompt = report.createElement("p");
    prompt.textContent = question;
    report.body.append(prompt);
  }

  const gallery = report.createElement("div");
  gallery.className = "photos";
  for (const [index, photo] of photos.entries()) {
    const figure = report.createElement("figure");
    const image = report.createElement("img");
    image.src = embeddedPhotos[index];
    image.alt = photo.original_filename;
    const caption = report.createElement("figcaption");
    const label = report.createElement("strong");
    label.textContent = photo.label;
    const filename = report.createElement("span");
    filename.textContent = photo.original_filename;
    const count = report.createElement("small");
    count.textContent = `Predicted apples · ${photo.detected_apple_count ?? "—"}`;
    caption.append(label, filename, count);
    figure.append(image, caption);
    gallery.append(figure);
  }

  const answer = report.createElement("div");
  answer.className = "answer";
  appendComparisonText(answer, comparison);
  report.body.append(gallery, answer);

  const file = new Blob(["<!doctype html>\n", report.documentElement.outerHTML], {
    type: "text/html;charset=utf-8",
  });
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  const timestamp = new Date().toISOString().slice(0, 19).replaceAll(":", "-");
  link.href = url;
  link.download = `orchard-comparison-${timestamp}.html`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
