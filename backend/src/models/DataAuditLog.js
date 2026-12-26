import mongoose from 'mongoose';

const dataAuditLogSchema = new mongoose.Schema(
  {
    run_id: { type: String, required: true, index: true },
    source: {
      type: String,
      required: true,
      enum: ['data.gov.in', 'CEDA', 'MSAMB', 'SYSTEM'],
    },
    operation: { type: String, required: true }, // e.g. 'sync_prices', 'sync_quantities', 'csv_import'
    started_at: { type: Date, required: true },
    finished_at: { type: Date },
    status: {
      type: String,
      required: true,
      enum: ['success', 'partial', 'failed', 'rate_limited'],
    },
    records_retrieved: { type: Number, default: 0 },
    records_inserted: { type: Number, default: 0 },
    records_duplicate: { type: Number, default: 0 },
    records_rejected: { type: Number, default: 0 },
    records_conflict: { type: Number, default: 0 },
    latest_observation_date: { type: String, default: null },
    error_message: { type: String, default: null },
    rejected_samples: [
      {
        row_number: Number,
        reason: String,
        raw: mongoose.Schema.Types.Mixed,
      },
    ],
  },
  { collection: 'data_audit_logs', timestamps: true }
);

dataAuditLogSchema.index({ source: 1, started_at: -1 });

export const DataAuditLog = mongoose.model('DataAuditLog', dataAuditLogSchema);
