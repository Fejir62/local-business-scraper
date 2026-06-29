const mongoose = require('mongoose');

const languageSchema = new mongoose.Schema({
  name: { type: String, required: true, unique: true }, // z.B. "Deutsch", "Englisch"
  isoCode: { type: String, required: true, unique: true }, // z.B. "de", "en" (ISO 639-1 Codes)
  flagUrl: { type: String }, // URL zum Bild der Sprachflagge
}, { timestamps: true });

module.exports = mongoose.models.Language || mongoose.model('Language', languageSchema);