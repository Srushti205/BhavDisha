import mongoose from 'mongoose';

const varietyAliasSchema = new mongoose.Schema(
  {
    commodity: { type: String, required: true },
    canonical_variety: { type: String, required: true },
    aliases: [{ type: String }],
    compatible_with: [{ type: String }],
  },
  { collection: 'variety_aliases', timestamps: true }
);

varietyAliasSchema.index({ commodity: 1, canonical_variety: 1 }, { unique: true });

export const VarietyAlias = mongoose.model('VarietyAlias', varietyAliasSchema);
