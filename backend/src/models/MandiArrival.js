import mongoose from 'mongoose';

const mandiArrivalSchema = new mongoose.Schema(
  {
    state: { type: String, required: true },
    district: { type: String, required: true },
    market: { type: String, required: true },
    market_id: { type: String, default: null },
    market_raw: { type: String },
    commodity: { type: String, required: true },
    commodity_raw: { type: String },
    variety: { type: String, default: 'All' },
    arrival_quantity: { type: Number, required: true },
    unit: { type: String, required: true }, // e.g. 'tonnes' or 'quintals'
    arrival_date: { type: String, required: true }, // YYYY-MM-DD
    fetched_at: { type: Date, required: true, default: Date.now },
    source: {
      type: String,
      required: true,
      enum: ['CEDA', 'MSAMB'],
    },
    ingestion_method: {
      type: String,
      required: true,
      enum: ['API', 'CSV'],
    },
    source_record_id: { type: String, default: null },
    data_status: {
      type: String,
      required: true,
      enum: ['validated', 'conflict', 'rejected'],
      default: 'validated',
    },
    raw_payload: { type: mongoose.Schema.Types.Mixed },
  },
  { collection: 'mandi_arrivals', timestamps: true }
);

mandiArrivalSchema.index(
  { source: 1, market: 1, commodity: 1, arrival_date: 1 },
  { unique: true }
);
mandiArrivalSchema.index({ market: 1, commodity: 1, arrival_date: -1 });

export const MandiArrival = mongoose.model('MandiArrival', mandiArrivalSchema);
