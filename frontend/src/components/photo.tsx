/** A plain photo that fills its frame. `alt` describes the picture; pass "" when it is decorative. */
export function Photo({ src, alt }: { src: string; alt: string }) {
  // Static files from /public/images; next/image would add nothing at these sizes.
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={src} alt={alt} className="block h-full w-full object-cover" />;
}
