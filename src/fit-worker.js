"use strict";
// Unpacks a picture file and shrinks it to the size the screen shows, away from the page's own thread: there each piece of the ground took
// a slow phone a frame or two as it came near. One at a time, so that only one is ever unpacked at its full size. Asked by fittedFile() in world.js.
let last = Promise.resolve();
onmessage = ({ data: { id, file, scale } }) => {
  last = last.then(async () => {
    try {
      const whole = await createImageBitmap(file);
      const width = Math.round(whole.width * scale), height = Math.round(whole.height * scale);
      const picture = scale === 1 ? whole : await createImageBitmap(whole, { resizeWidth: width, resizeHeight: height, resizeQuality: "high" });
      if (picture !== whole) whole.close();
      if (picture.width !== width || picture.height !== height) throw new Error("not resized");
      postMessage({ id, picture }, [picture]);
    } catch {
      postMessage({ id, picture: null }); // the page does it itself then
    }
  });
};
