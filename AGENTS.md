## Weekly overview design

When preparing AI AI Corner’s weekly news overview, use the publication date passed to
`newsletter_studio.build_workspace`. The builder selects the artwork by ISO week and year.
Keep the warm paper, serif “Weekly overview” title on the left, small labelled illustration
on the right, reading list grouped by publisher and newsletter draft on the right.
The mobile layout follows the existing responsive template.

For an individually art-directed issue, choose one visual idea from its stories. Vary
the medium across neighbouring issues: photographic collage, waveform, optical study,
typographic print or an isometric scene. Save the artwork alone as a WebP in
`studio/covers/`. Compose for a roughly 7:4 frame, keep the lower left clear for the
week label and check the narrow mobile crop. In `studio/covers/editions.json` add the
ISO week key, image filename, dark ink for the publisher and draft headers, and a
light accent legible against that ink. Set the week label in the template.

Build the regular overview to check the result. A week without a commissioned image
gets a deterministic illustration and palette during the same build. When comparing
future issues, show full-page previews side by side in date order.
