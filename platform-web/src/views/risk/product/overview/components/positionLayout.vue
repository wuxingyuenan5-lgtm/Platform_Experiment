<template>
  <PositionElm :product="product" :productChildren="productChildren" />
  <!-- <div>
    <template v-if="product?.value.includes(AccountType.SHFE)">
      <positionFutureElm :productChildrenRisk="productChildrenRisk" />
    </template>
    <template v-else>
      <PositionElm :product="product" :productChildren="productChildren" />
    </template>
  </div> -->
</template>
<script lang="tsx" setup>
  import PositionElm from './position.vue';
  

  defineProps({
    product: {
      type: Object as PropType<any>,
      default: () => ({}),
    },
    productChildren: {
      type: Object as PropType<any>,
      default: () => ({}),
    },
    // productChildrenRisk: {
    //   type: Array as PropType<any>,
    //   default: () => [],
    // },
    loading: {
      type: Boolean,
      default: false,
    },
  });
</script>
