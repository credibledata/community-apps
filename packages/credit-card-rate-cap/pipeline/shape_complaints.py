"""Shape the CFPB Consumer Complaint Database to credit card complaints, one row per complaint.

Reads  <raw>/complaints.csv.zip   (pipeline/fetch.sh)
Writes <out>/complaints.parquet

Keeps the products "Credit card" and "Credit card or prepaid card", without the prepaid, gift, payroll and
government benefit sub-products. Drops the ZIP code, the company's public response and the date sent to the
company (the bulk file carries no narrative text). Streams the zip in chunks, so memory stays small.

    python3 -I pipeline/shape_complaints.py /tmp/raw /tmp/shaped
"""
import sys, os, zipfile
import pandas as pd, pyarrow as pa, pyarrow.parquet as pq

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
NOT_CARD = {"General-purpose prepaid card", "Government benefit card", "Gift card", "Payroll card",
            "Student prepaid card"}
cols = {"Complaint ID": "complaint_id", "Date received": "date_received", "Product": "product",
        "Sub-product": "sub_product", "Issue": "issue", "Sub-issue": "sub_issue", "Company": "company",
        "State": "state", "Tags": "tags", "Submitted via": "submitted_via",
        "Company response to consumer": "company_response", "Timely response?": "timely"}
z = zipfile.ZipFile(os.path.join(raw, "complaints.csv.zip"))
name = [n for n in z.namelist() if n.endswith(".csv")][0]
writer, n_in, n_out = None, 0, 0
with z.open(name) as f:
    for chunk in pd.read_csv(f, usecols=list(cols), dtype=str, chunksize=200_000):
        n_in += len(chunk)
        c = chunk.rename(columns=cols)
        c = c[c["product"].isin(["Credit card", "Credit card or prepaid card"]) & ~c["sub_product"].isin(NOT_CARD)]
        c["complaint_id"] = c["complaint_id"].astype("int64")
        c["date_received"] = pd.to_datetime(c["date_received"]).dt.date
        c["timely"] = c["timely"].map({"Yes": True, "No": False})
        t = pa.Table.from_pandas(c, preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(os.path.join(out, "complaints.parquet"), t.schema)
        writer.write_table(t.cast(writer.schema))
        n_out += len(c)
        print(f"read {n_in:,} kept {n_out:,}", flush=True)
writer.close()
print(f"done: {n_in:,} complaints in, {n_out:,} credit card complaints out")
