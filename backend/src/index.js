import cors from 'cors';
import dotenv from 'dotenv';
import express from 'express';
import { connectDB, getDbStatus } from './config/db.js';
import { MandiPrice } from './models/MandiPrice.js';
import mandiRoutes from './routes/mandiRoutes.js';
import { seedMasterData } from './services/masterData.js';
import { runFullSync, startScheduler } from './services/syncOrchestrator.js';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 5000;

app.use(cors());
app.use(express.json());

app.get('/api/health', (req, res) => {
  res.json({
    status: 'ok',
    message: 'BhavDisha backend is running',
    db: getDbStatus(),
  });
});

app.use('/api', mandiRoutes);

// Global JSON error handler
app.use((err, req, res, next) => {
  void next;
  console.error('Unhandled API error:', err);
  res.status(err.status || 500).json({ error: err.message || 'Internal server error' });
});

async function start() {
  await connectDB();
  await seedMasterData();
  if (process.env.DISABLE_SCHEDULER !== 'true') {
    startScheduler();
  }
  app.listen(PORT, () => {
    console.log(`Server running on http://localhost:${PORT}`);
    if (process.env.AUTO_INITIAL_SYNC !== 'false') {
      MandiPrice.estimatedDocumentCount()
        .then((count) => {
          if (count === 0) {
            console.log('Database is empty — running initial background sync...');
            return runFullSync({ lookbackDays: 14 });
          }
          return null;
        })
        .catch((err) => console.error('Initial sync error:', err.message));
    }
  });
}

start().catch((err) => {
  console.error('Failed to start BhavDisha backend:', err);
  process.exit(1);
});
