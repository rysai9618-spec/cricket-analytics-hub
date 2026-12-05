import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, beforeEach, vi } from 'vitest';
afterEach(()=>cleanup());
class ResizeObserverStub { observe(){} unobserve(){} disconnect(){} }
globalThis.ResizeObserver=ResizeObserverStub;
window.scrollTo=()=>{};
HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};

// JSDOM has no layout. Give only chart containers a test viewport so Recharts
// renders its real SVG rather than warning about an artificial zero-size box.
const originalRect=HTMLElement.prototype.getBoundingClientRect;
beforeEach(()=>{
  vi.spyOn(HTMLElement.prototype,'getBoundingClientRect').mockImplementation(function(this:HTMLElement){
    return this.classList.contains('recharts-responsive-container')?new DOMRect(0,0,640,270):originalRect.call(this);
  });
});
