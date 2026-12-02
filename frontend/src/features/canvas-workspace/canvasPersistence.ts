export async function saveBeforeCanvasSwitch(options: {
  hasUnsavedChanges: boolean;
  save: () => Promise<boolean>;
  commitSwitch: () => Promise<void>;
  onSaveFailed: () => void;
}): Promise<boolean> {
  if (options.hasUnsavedChanges && !(await options.save())) {
    options.onSaveFailed();
    return false;
  }
  await options.commitSwitch();
  return true;
}
