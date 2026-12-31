export const MAX_UPLOAD = 4 * 1024 * 1024; // the same limit as quoteshop/api.py
const LONGEST_SIDE = 3500; // pixels; still sharp enough to read small dimensions

/** Phone photos are often over the limit, so make big images smaller instead of turning them away. */
export async function shrinkIfBig(file: File): Promise<File> {
  if (file.size <= MAX_UPLOAD || !/\.(png|jpe?g|webp)$/i.test(file.name)) return file;
  const image = await createImageBitmap(file).catch(() => null); // also turns sideways photos upright
  if (!image) throw new Error("That image couldn't be opened. Try a different file.");
  const canvas = document.createElement("canvas");
  const brush = canvas.getContext("2d");
  for (let side = LONGEST_SIDE; brush && side > 1000; side *= 0.75) {
    const scale = Math.min(1, side / Math.max(image.width, image.height));
    canvas.width = Math.round(image.width * scale);
    canvas.height = Math.round(image.height * scale);
    brush.fillStyle = "#fff"; // see-through areas would turn black in a JPEG
    brush.fillRect(0, 0, canvas.width, canvas.height);
    brush.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    if (blob && blob.size <= MAX_UPLOAD) {
      image.close();
      return new File([blob], file.name.replace(/\.\w+$/, ".jpg"), { type: "image/jpeg" });
    }
  }
  image.close();
  return file; // upload() explains that it's too big
}
