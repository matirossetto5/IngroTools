/** Tailwind común: además de la herramienta, mira las clases que usan las piezas compartidas. */
module.exports = (contenido) => ({
  content: [...contenido, `${__dirname}/*.tsx`],
  theme: { extend: {} },
  plugins: [],
});
