import mongoose from 'mongoose';

let memoryServer = null;
let dbStatus = {
  mode: 'disconnected', // 'persistent' | 'in-memory' | 'in-memory-fallback'
  host: null,
  name: null,
  warning: null,
};

export function getDbStatus() {
  return {
    ...dbStatus,
    readyState: mongoose.connection.readyState,
  };
}

export async function connectDB() {
  if (mongoose.connection.readyState === 1) return mongoose.connection;

  let uri = (process.env.MONGODB_URI || '').trim();
  const useMemory = process.env.USE_IN_MEMORY_DB === 'true';

  if (useMemory || !uri) {
    const { MongoMemoryServer } = await import('mongodb-memory-server');
    memoryServer = await MongoMemoryServer.create();
    uri = memoryServer.getUri();
    await mongoose.connect(uri, { serverSelectionTimeoutMS: 5000 });
    dbStatus = {
      mode: 'in-memory',
      host: 'memory',
      name: mongoose.connection.name,
      warning: 'Using temporary in-memory MongoDB. Set MONGODB_URI in backend/.env for persistent storage.',
    };
    console.log('Connected to in-memory MongoDB (set MONGODB_URI later for persistence)');
    return mongoose.connection;
  }

  try {
    await mongoose.connect(uri, { serverSelectionTimeoutMS: 5000 });
    dbStatus = {
      mode: 'persistent',
      host: mongoose.connection.host,
      name: mongoose.connection.name,
      warning: null,
    };
    console.log(`MongoDB connected: ${mongoose.connection.name}`);
    return mongoose.connection;
  } catch (err) {
    if (process.env.NODE_ENV === 'production') {
      throw err;
    }
    console.warn(`MongoDB connection failed (${err.message}). Falling back to in-memory MongoDB for dev.`);
    const { MongoMemoryServer } = await import('mongodb-memory-server');
    memoryServer = await MongoMemoryServer.create();
    const memUri = memoryServer.getUri();
    await mongoose.connect(memUri, { serverSelectionTimeoutMS: 5000 });
    dbStatus = {
      mode: 'in-memory-fallback',
      host: 'memory',
      name: mongoose.connection.name,
      warning: `Could not reach configured MONGODB_URI (${err.message}). Running on temporary in-memory MongoDB.`,
    };
    return mongoose.connection;
  }
}

export async function disconnectDB() {
  await mongoose.disconnect();
  if (memoryServer) {
    await memoryServer.stop();
    memoryServer = null;
  }
  dbStatus = { mode: 'disconnected', host: null, name: null, warning: null };
}
