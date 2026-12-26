import mongoose from 'mongoose';

const commodityMasterSchema = new mongoose.Schema(
  {
    canonical_name: { type: String, required: true, unique: true, index: true },
    ceda_commodity_id: { type: Number },
    aliases: [{ type: String }],
    is_target_commodity: { type: Boolean, default: true },
  },
  { collection: 'commodity_master', timestamps: true }
);

commodityMasterSchema.index({ aliases: 1 });

export const CommodityMaster = mongoose.model('CommodityMaster', commodityMasterSchema);
