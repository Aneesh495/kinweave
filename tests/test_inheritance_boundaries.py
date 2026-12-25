from random import Random
import unittest
from kinweave.inheritance import genomes, segment_spans, summarize, transmit

class InheritanceBoundaryTests(unittest.TestCase):
    def test_invalid_chromosome_lengths_and_strand_rejected(self):
        x=(((0.,1),),((0.,2),))
        for length in (0.,-1.,float("nan"),float("inf")):
            with self.assertRaises(ValueError): transmit(x,length,0,[])
            with self.assertRaises(ValueError): genomes([()],Random(1),[length])
            if length!=float("inf"):
                with self.assertRaises(ValueError): list(segment_spans(x,x,length))
            with self.assertRaises(ValueError): summarize((x,),(x,),0,[length])
        for chosen in (-1,2,0.0):
            with self.assertRaises(ValueError): transmit(x,1.,chosen,[])
        self.assertEqual(transmit(x,1.,0,[.25,.75]),((0.,1),(.25,2),(.75,1)))

    def test_invalid_mosaic_rejected_before_traversal(self):
        good=(((0.,1),),((0.,2),))
        for bad in (((),good[1]),(((.1,1),),good[1]),
                    (((0.,1),(0.,2)),good[1]),(((0.,1),(1.,2)),good[1])):
            with self.assertRaises(ValueError): transmit(bad,1.,0,[])
            with self.assertRaises(ValueError): list(segment_spans(bad,good,1.))
        self.assertEqual(list(segment_spans(good,good,1.)),[1.])

    def test_iterable_lengths_are_validated_and_reused_for_each_person(self):
        result=genomes([(),()],Random(1),(x for x in (1.,2.)))
        self.assertEqual([len(g) for g in result],[2,2])
