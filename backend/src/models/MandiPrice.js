import mongoose from 'mongoose';

const mandiPriceSchema = new mongoose.Schema(
  {
    state: { type: String, required: true },
    district: { type: String, required: true },
    market: { type: String, required: true },
    market_id: { type: String, default: null },
    market_raw: { type: String },
    commodity: { type: String, required: true },
    commodity_raw: { type: String },
    variety: { type: String, required: true, default: 'Other' },
    variety_raw: { type: String },
    grade: { type: String, default: null },
    min_price: { type: Number, required: true },
    max_price: { type: Number, required: true },
    modal_price: { type: Number, required: true },
    unit: { type: String, required: true, default: 'INR/quintal' },
    price_date: { type: String, required: true }, // YYYY-MM-DD
    fetched_at: { type: Date, required: true, default: Date.now },
    source: {
      type: String,
      required: true,
      enum: ['data.gov.in', 'CEDA', 'MSAMB'],
    },
    ingestion_method: {
      type: String,
      required: true,
      enum: ['API', 'CSV'],
    },
    source_record_id: { type: String, default: null },
    agmarknet_dedup_key: { type: String, index: true },
    agmarknet_overlap_with: [{ type: String }],
    data_status: {
      type: String,
      required: true,
      enum: ['validated', 'conflict', 'rejected'],
      default: 'validated',
    },
    conflict_notes: { type: String, default: null },
    raw_payload: { type: mongoose.Schema.Types.Mixed },
  },
  { collection: 'mandi_prices', timestamps: true }
);

mandiPriceSchema.index(
  { source: 1, market: 1, commodity: 1, variety: 1, price_date: 1 },
  { unique: true }
);
mandiPriceSchema.index({ market: 1, commodity: 1, price_date: -1 });
mandiPriceSchema.index({ price_date: -1 });

export const MandiPrice = mongoose.model('MandiPrice', mandiPriceSchema);
