import mongoose from 'mongoose';

const mandiMasterSchema = new mongoose.Schema(
  {
    canonical_id: { type: String, required: true, unique: true, index: true },
    canonical_name: { type: String, required: true },
    state: { type: String, required: true, default: 'Maharashtra' },
    district: { type: String, required: true },
    ceda_state_id: { type: Number },
    ceda_district_id: { type: Number },
    ceda_market_ids: [{ type: Number }],
    aliases: [{ type: String }],
    distance_km: { type: Number },
    is_target_market: { type: Boolean, default: true },
  },
  { collection: 'mandi_master', timestamps: true }
);

mandiMasterSchema.index({ aliases: 1 });

export const MandiMaster = mongoose.model('MandiMaster', mandiMasterSchema);
