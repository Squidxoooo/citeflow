// The browser normally extends a drag over blank space to the start/end
// of the absolutely positioned text layer. Snap the endpoint to the
// closest printed line instead, while keeping a real, copyable selection.
export function enablePdfSelection(layer: HTMLElement) {
  const sheet = layer.closest<HTMLElement>(".sheet")!;
  const events = new AbortController();
  const { signal } = events;
  let frame = 0;
  let stopDrag: (() => void) | undefined;
  layer.addEventListener(
    "pointerdown",
    (start) => {
      // Keep the native handles on touch and native word selection on double click.
      if (
        start.pointerType !== "mouse" ||
        start.button ||
        start.shiftKey ||
        layer.matches("[data-main-rotation]:not([data-main-rotation='0'])")
      )
        return;
      stopDrag?.();
      const selection = window.getSelection();
      if (!selection) return;
      const origin = layer.getBoundingClientRect();
      const spans = Array.from(
        layer.querySelectorAll<HTMLElement>("span:not(.markedContent)"),
      ).flatMap((el) => {
        const node = el.firstChild;
        if (!(node instanceof Text) || !node.data.trim() || el.dir === "rtl")
          return [];
        const { left, right, top, bottom, width, height } =
          el.getBoundingClientRect();
        return width && height
          ? [
              {
                node,
                left: left - origin.left,
                right: right - origin.left,
                top: top - origin.top,
                bottom: bottom - origin.top,
              },
            ]
          : [];
      });
      if (!spans.length || (start.target as Element).closest('[dir="rtl"]'))
        return;
      const caret = (event: PointerEvent) => {
        const bounds = layer.getBoundingClientRect();
        const x = event.clientX - bounds.left,
          y = event.clientY - bounds.top;
        let best = Infinity,
          hit = spans[0];
        for (const span of spans) {
          const dx = Math.max(0, span.left - x, x - span.right);
          const dy = Math.max(0, span.top - y, y - span.bottom);
          const score =
            dx + dy * 6 + Math.abs(y - (span.top + span.bottom) / 2) * 0.15;
          if (score < best) {
            best = score;
            hit = span;
          }
        }
        const { node, left, right } = hit;
        if (right - x <= 1.25 && /[.!?]$/.test(node.data))
          return { node, offset: node.length };
        if (x <= left || x >= right)
          return { node, offset: x <= left ? 0 : node.length };
        // Use actual glyph widths, including the PDF.js scale transform.
        const range = document.createRange();
        let lo = 0,
          hi = node.length;
        while (lo < hi) {
          const mid = (lo + hi) >>> 1;
          range.setStart(node, mid);
          range.setEnd(node, mid + 1);
          const box = range.getBoundingClientRect();
          if (event.clientX < (box.left + box.right) / 2) hi = mid;
          else lo = mid + 1;
        }
        if (lo > 0 && /[\uDC00-\uDFFF]/.test(node.data[lo] || "")) lo++;
        return { node, offset: lo };
      };
      const anchor = caret(start);
      let last = start,
        dragging = false;
      // Prevent Chromium's native selection from racing a drag to the
      // page boundary between animation frames. Keep multi-click selection.
      layer.addEventListener(
        "mousedown",
        (e) => {
          if (e.detail === 1) {
            e.preventDefault();
            selection.collapse(anchor.node, anchor.offset);
          }
        },
        { once: true, signal },
      );
      const drag = new AbortController();
      stopDrag = () => {
        drag.abort();
        cancelAnimationFrame(frame);
        frame = 0;
      };
      function extend() {
        frame = 0;
        const box = sheet.getBoundingClientRect();
        const edge = (n: number, min: number, max: number) =>
          Math.min(20, Math.max(-20, n - Math.max(min, Math.min(max, n))));
        const dy = edge(last.clientY, box.top, box.bottom);
        const dx = edge(last.clientX, box.left, box.right);
        if (dy || dx) sheet.scrollBy(dx, dy);
        const end = caret(last);
        selection!.setBaseAndExtent(
          anchor.node,
          anchor.offset,
          end.node,
          end.offset,
        );
        if ((dy || dx) && !drag.signal.aborted)
          frame = requestAnimationFrame(extend);
      }
      window.addEventListener(
        "pointermove",
        (event) => {
          if (event.pointerId !== start.pointerId) return;
          if (
            !dragging &&
            Math.hypot(
              event.clientX - start.clientX,
              event.clientY - start.clientY,
            ) < 3
          )
            return;
          if (!dragging) {
            dragging = true;
            layer.setPointerCapture(start.pointerId);
          }
          last = event;
          if (!frame) frame = requestAnimationFrame(extend);
        },
        { signal: drag.signal },
      );
      window.addEventListener(
        "pointerup",
        (event) => {
          if (event.pointerId !== start.pointerId) return;
          stopDrag?.();
          if (dragging) {
            last = event;
            extend();
          }
        },
        { signal: drag.signal },
      );
      window.addEventListener("pointercancel", stopDrag, {
        signal: drag.signal,
      });
      window.addEventListener("blur", stopDrag, { signal: drag.signal });
    },
    { signal },
  );
  layer.addEventListener("dragstart", (e) => e.preventDefault(), { signal });
  return () => {
    stopDrag?.();
    events.abort();
  };
}
