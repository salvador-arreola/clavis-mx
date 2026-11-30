import { connectFirestoreEmulator, getFirestore } from 'firebase/firestore'
import { app, useEmulators } from './firebase'

// Kept apart from firebase.ts so only the dashboard downloads Firestore.
export const db = getFirestore(app)
if (useEmulators) connectFirestoreEmulator(db, '127.0.0.1', 8081)
