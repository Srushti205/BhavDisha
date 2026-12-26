import mongoose from 'mongoose';

const csvImportLogSchema = new mongoose.Schema(
  {
    import_id: { type: String, required: true, unique: true },
    original_filename: { type: String, required: true },
    archived_path: { type: String, required: true },
    uploaded_at: { type: Date, required: true, default: Date.now },
    column_mapping: { type: mongoose.Schema.Types.Mixed },
    total_rows: { type: Number, default: 0 },
    accepted_count: { type: Number, default: 0 },
    duplicate_count: { type: Number, default: 0 },
    rejected_count: { type: Number, default: 0 },
    conflict_count: { type: Number, default: 0 },
    error_rows: [
      {
        row_number: Number,
        reason: String,
        raw: mongoose.Schema.Types.Mixed,
      },
    ],
    status: {
      type: String,
      required: true,
      enum: ['completed', 'completed_with_errors', 'failed'],
    },
  },
  { collection: 'csv_import_logs', timestamps: true }
);

csvImportLogSchema.index({ uploaded_at: -1 });

export const CsvImportLog = mongoose.model('CsvImportLog', csvImportLogSchema);
