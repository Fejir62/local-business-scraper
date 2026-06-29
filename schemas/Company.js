const mongoose = require('mongoose');

const companySchema = new mongoose.Schema({
  name: { type: String, required: true },
  category: { type: mongoose.Schema.Types.ObjectId, ref: 'Category', required: true },
  tags: [{
    name: { type: String, required: true },
    imageUrl: { type: String }, // URL für das Tag-Bild
    isSelected: { type: Boolean, default: false }, // Beibehalten von deinem ursprünglichen Feld
  }],
  services: [{
    name: { type: String, required: true },
    // Falls Services später mehr Details benötigen (z.B. Preis, Dauer), könnte dies ein eigenes Schema werden
    // description: { type: String },
    // price: { type: Number },
  }],
  languages: [{ type: mongoose.Schema.Types.ObjectId, ref: 'Language' }], // Referenziert die Language Collection
  address: {
    street: { type: String },
    city: { type: String },
    postalCode: { type: String },
    state: { type: String }, // Bundesland
    country: { type: String },
  },
  googleRating: { type: Number }, // Google Maps Rating (totalScore)
  googleReviewsCount: { type: Number }, // Number of Google reviews
  googleMapsUrl: { type: String }, // Google Maps URL
  description: { type: String }, // For future use
  location: { // GeoJSON Feld
    type: {
      type: String,
      enum: ['Point'],
      default: 'Point'
    },
    coordinates: { // [longitude, latitude]
      type: [Number],
      default: [0, 0]
      // index: '2dsphere' // Wichtig für Geospatial Queries, bei Bedarf einkommentieren
    }
  },
  phoneNumber: { type: String },
  email: { type: String }, // Optional: Regex-Validierung für E-Mail-Format
  website: { type: String }, // Optional: Validierung für URL-Format
  socialMedia: [{
    platform: { type: String, required: true }, // z.B. "Facebook", "Instagram", "X", "LinkedIn"
    link: { type: String, required: true },
  }],
  openingHours: [{
    dayOfWeek: {
      type: String,
      enum: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday', 'PublicHoliday'],
      required: true
    },
    opens: { type: String }, // Format: "HH:MM", z.B. "09:00"
    closes: { type: String }, // Format: "HH:MM", z.B. "17:30"
    isClosed: { type: Boolean, default: false } // Wenn true, oder wenn opens/closes null sind, ist geschlossen
  }],
  isPremium: { type: Boolean, default: false },
  logoUrl: { type: String },
  isVerified: { type: Boolean, default: false },
  score: { type: Number, default: 0 }, // Wichtung / Score
  source: { type: String }, // Quelle der Daten
}, { timestamps: true });

// Optional: Geospatial Index erstellen, falls noch nicht im Schema-Feld selbst geschehen
// companySchema.index({ location: '2dsphere' });

const Company = mongoose.models.Company || mongoose.model('Company', companySchema);
export default Company;