module.exports = {
  root: true,
  extends: ['@vben'],
  parserOptions: {
    // Type information is not usable for lint here and costs a great deal.
    // `tsc` has no `.vue` extension support, so no `.vue` file belongs to any
    // project: a `project` setting made shared components fail with "was not
    // found by the project service", and the inherited glob
    // `./tsconfig.*?.json` could not even match `tsconfig.json` where they are
    // listed. Matching the four build projects made ESLint construct several
    // overlapping TypeScript programs; a full run took 14 minutes and still
    // reported 59 parse failures. No enabled rule requires type information
    // (`@typescript-eslint/recommended`, not the type-checked variant), so the
    // parser runs without a project and lints every source file.
    project: null,
    tsconfigRootDir: __dirname,
  },
  rules: {
    'no-undef': 'off',
    '@typescript-eslint/no-unused-vars': [1],
  },
  overrides: [
    {
      files: ['src/views/hedgeBoard/aShare/index.vue'],
      rules: {
        // CompactSegmentTabs declares the explicit Vue model event name `update:modelValue`.
        'vue/v-on-event-hyphenation': 'off',
      },
    },
    {
      files: ['playwright.platform-visual.config.ts', 'e2e/platform-visual/**/*.ts'],
      parserOptions: {
        project: ['./tsconfig.platform-visual.json'],
      },
    },
  ],
};
