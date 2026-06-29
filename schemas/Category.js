const mongoose = require('mongoose');

const categorySchema = new mongoose.Schema({
  name: { type: String, required: true },
  parentCategory: { type: String, required: true },
  tags: [{
    name: { type: String, required: true },
    imageUrl: { type: String },
    isActive: { type: Boolean, default: true },
  }],
  keywords: [{ type: String }], // Für die Suchmaschine
  allowsServices: { type: Boolean, default: false },
}, { timestamps: true });

// WICHTIG: Text-Index für die Suche erstellen
categorySchema.index({ name: 'text', parentCategory: 'text', keywords: 'text' });

module.exports = mongoose.models.Category || mongoose.model('Category', categorySchema);