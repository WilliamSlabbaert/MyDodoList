/** Bytes as a short label: "12 KB", "3.4 MB" (anything under 1 KB shows as 1 KB). */
export const fileSize = (bytes: number) =>
	bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
