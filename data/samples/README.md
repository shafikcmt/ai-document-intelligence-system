# Demo files
Synthetic invoices for trying the app (upload all at once).
- `inv_*.pdf/png/jpg/tiff/xlsx/csv`: valid invoices (digital PDF, scanned PDF, images, spreadsheets). Files whose total was deliberately broken should land in **needs review**.
- `corrupt.pdf`, `corrupt.xlsx`, `empty.csv`: corrupted files, expected **failed**.
- `zz_duplicate.pdf`: same invoice number + supplier as an earlier file, expected **duplicate** flag.
- `missing_fields.pdf`: no invoice number/date, expected **null fields + needs review**.
`labels.json` holds the ground truth.
