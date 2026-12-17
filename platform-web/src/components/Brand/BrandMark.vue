<template>
  <svg
    class="brand-crystal"
    :viewBox="compact ? '275 0 630 319' : '275 0 630 392'"
    aria-hidden="true"
    focusable="false"
  >
    <defs>
      <filter :id="tone" color-interpolation-filters="sRGB">
        <feColorMatrix type="saturate" values="0" />
        <feComponentTransfer>
          <feFuncR
            type="table"
            :tableValues="isDark ? '.97 .83 .61 .33 .14 .083' : '0 .15 .36 .61 .87 1'"
          />
          <feFuncG
            type="table"
            :tableValues="isDark ? '.98 .895 .725 .49 .285 .18' : '0 .15 .36 .61 .87 1'"
          />
          <feFuncB
            type="table"
            :tableValues="isDark ? '1 .97 .85 .68 .48 .315' : '0 .15 .36 .61 .87 1'"
          />
          <feFuncA type="gamma" amplitude="1" exponent=".78" offset="0" />
        </feComponentTransfer>
      </filter>
    </defs>
    <image
      :href="logo"
      width="1180"
      height="400"
      :filter="`url(#${tone})`"
      :clip-path="compact ? 'inset(0 0 20% 0)' : undefined"
    />
    <g class="crystal-cuts" stroke-linejoin="round">
      <path
        fill="#0c1018"
        opacity=".18"
        d="M585 10 540 178 459 162Z M589 12 657 218 712 162Z M411 233 506 287 484 309Z M685 311 757 233 674 271Z"
      />
      <path
        fill="#fff"
        opacity=".29"
        d="M585 12 511 130 540 178Z M588 13 658 216 634 127Z M309 168 394 210 371 253Z M858 168 771 207 795 250Z"
      />
      <path
        fill="none"
        stroke="#fff"
        stroke-width="4"
        opacity=".66"
        d="M458 163 585 10 711 162M586 11 586 102M404 230 511 230M661 230 760 230M448 177 583 310 718 177"
      />
      <path
        fill="none"
        stroke="currentColor"
        stroke-width="3"
        opacity=".55"
        d="M298 169 371 271 451 187 582 317 717 187 794 270 867 169M484 312H683"
      />
      <path
        fill="#fff"
        opacity=".88"
        d="M585 9 592 73 585 106 580 76Z M532 224 583 227 647 224 583 232Z"
      />
    </g>
  </svg>
</template>
<script setup lang="ts">
  import { useId } from 'vue';
  import logo from '@/assets/svg/logo.png';
  import { useDarkModeTheme } from '@/hooks/setting/useDarkModeTheme';

  defineProps<{ compact?: boolean }>();
  const tone = 'crystal-' + useId();
  const { isDark } = useDarkModeTheme();
</script>
<style scoped>
  .brand-crystal {
    display: block;
    width: 100%;
    height: 100%;
    overflow: hidden;
    color: #242424;
  }

  html[data-theme='dark'] .brand-crystal {
    color: #c0daff;
  }
</style>
