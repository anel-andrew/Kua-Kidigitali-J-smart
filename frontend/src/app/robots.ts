import type { MetadataRoute } from "next";

// Public pages may be indexed. Signed-in areas have nothing for a crawler and stay out.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: "/",
        disallow: ["/api/", "/studio", "/jifunze", "/tathmini", "/alama", "/kazi", "/msaidizi", "/wasifu", "/malipo", "/karibu"],
      },
    ],
  };
}
